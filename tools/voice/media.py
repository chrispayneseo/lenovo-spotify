"""What the clock's Media page shows: what Sonarr/Radarr are looking for, what qBittorrent is downloading, what is new in Plex.
Standard library only. Read-only: this module never changes anything in those apps.

The reply shapes below (Sonarr/Radarr v3, qBittorrent WebUI v2, Plex /library/recentlyAdded) are written from public descriptions and are NOT
yet checked against the live services: after setting it up, compare `curl -H "X-Token: ..." http://<dell>:8765/home/media` with what the apps
show, and with tools/voice/test_media.py. Replies are read tolerantly (a missing field gives a shorter answer, not a crash).

Each source fails on its own: its part of the answer keeps the last good copy (with its age in `ages`) and `errors` says "not reachable" or
"rejected" (401/403, or qBittorrent's "Fails." login). Keys, passwords and tokens go only in request headers or the login form, and are never
part of the answer or the log. The whole answer is cached `ttl` seconds.
"""
import datetime as dt, json, threading, time, urllib.error, urllib.parse, urllib.request

UA = "clock-home/1"
MAX_LOOKING, MAX_DOWNLOADING, MAX_PLEX = 40, 30, 20          # what is sent; the page scrolls through all of it


class Rejected(Exception):
    """The app answered 401/403 (wrong key, token or login)."""


def http(method, url, headers, post=None, timeout=10):
    """The real transport: (status, body bytes, response headers). Connection problems raise OSError; HTTP errors are returned, not raised."""
    h = dict(headers); h["User-Agent"] = UA
    req = urllib.request.Request(url, data=post, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(2_000_000), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(65536), dict(e.headers)


# ---------------------------------------------------------------- pure parsers
def parse_arr_commands(js):
    """Running searches -> {("s", seriesId), ("m", movieId), ("e", episodeId)} (queued or started only)."""
    out = set()
    for c in js if isinstance(js, list) else []:
        if not isinstance(c, dict) or c.get("status") not in ("queued", "started"): continue
        b = c.get("body") if isinstance(c.get("body"), dict) else {}
        if b.get("seriesId") is not None: out.add(("s", b["seriesId"]))
        for k, key in (("movieIds", "m"), ("episodeIds", "e")):
            for i in b.get(k) or []: out.add((key, i))
    return out


def parse_arr_queued_ids(js, kind):
    """Episode ids (tv) or film ids (movie) that are in the download queue and moving: they are not "looking for" any more. Paused, failed and warning items stay in the looking list."""
    out = set()
    recs = js.get("records") if isinstance(js, dict) else None
    for r in recs if isinstance(recs, list) else []:
        if not isinstance(r, dict) or r.get("status") in ("paused", "failed", "warning"): continue
        i = (r.get("episodeId") or (r.get("episode") or {}).get("id")) if kind == "tv" else (r.get("movieId") or (r.get("movie") or {}).get("id"))
        if i is not None: out.add(i)
    return out


def parse_arr_wanted(js, kind, searching=frozenset(), queued=frozenset()):
    """Missing items -> [{title, note}]. tv: one row per series+season ("Show S03", "missing 2 eps"); movie: "not found yet". A running search says "searching".
    Episodes/films in `queued` (already downloading) are left out; a show whose missing episodes are all queued disappears."""
    recs = js.get("records") if isinstance(js, dict) else None
    out, order = [], {}
    for r in recs if isinstance(recs, list) else []:
        if not isinstance(r, dict) or r.get("id") in queued: continue
        if kind == "movie":
            title = str(r.get("title") or "").strip()
            if title: out.append({"title": title, "note": "searching" if ("m", r.get("id")) in searching else "not found yet"})
            continue
        show = str((r.get("series") or {}).get("title") or "").strip()
        if not show: continue
        key = (r.get("seriesId", show), r.get("seasonNumber"))
        if key not in order:
            order[key] = {"title": "%s S%02d" % (show, r["seasonNumber"]) if isinstance(r.get("seasonNumber"), int) else show, "n": 0, "searching": False}
            out.append(order[key])
        g = order[key]; g["n"] += 1
        g["searching"] = g["searching"] or ("s", r.get("seriesId")) in searching or ("e", r.get("id")) in searching
    if kind == "movie": return out
    return [{"title": g["title"], "note": "searching" if g["searching"] else "missing %d ep%s" % (g["n"], "" if g["n"] == 1 else "s")} for g in out]


def parse_arr_queue(js):
    """Sonarr/Radarr queue -> {lower-case download hash: clean title}, to name torrents properly."""
    out = {}
    recs = js.get("records") if isinstance(js, dict) else None
    for r in recs if isinstance(recs, list) else []:
        if not isinstance(r, dict) or not r.get("downloadId"): continue
        title = ""
        if isinstance(r.get("series"), dict) and r["series"].get("title"):
            ep = r.get("episode") if isinstance(r.get("episode"), dict) else {}
            title = str(r["series"]["title"])
            if isinstance(ep.get("seasonNumber"), int) and isinstance(ep.get("episodeNumber"), int): title += " S%02dE%02d" % (ep["seasonNumber"], ep["episodeNumber"])
        elif isinstance(r.get("movie"), dict) and r["movie"].get("title"):
            title = str(r["movie"]["title"])
        if title: out[str(r["downloadId"]).lower()] = title
    return out


def parse_qbit(torrents, clean):
    """Active downloads -> {items: [{title, pct, speed}] (fastest first, max 30), more: how many more, speed: total bytes/s}."""
    rows = []
    for t in torrents if isinstance(torrents, list) else []:
        if not isinstance(t, dict): continue
        title = clean.get(str(t.get("hash", "")).lower()) or str(t.get("name") or "").strip()
        if not title: continue
        rows.append({"title": title, "pct": int(round(float(t.get("progress") or 0) * 100)), "speed": int(t.get("dlspeed") or 0)})
    rows.sort(key=lambda x: -x["speed"])
    return {"items": rows[:MAX_DOWNLOADING], "more": max(0, len(rows) - MAX_DOWNLOADING), "speed": sum(x["speed"] for x in rows)}


def parse_plex_recent(js, now):
    """/library/recentlyAdded -> [{title, when}] newest first, max 20. when: today, yesterday, N days ago."""
    meta = ((js or {}).get("MediaContainer") or {}).get("Metadata") if isinstance(js, dict) else None
    today = dt.datetime.fromtimestamp(now).date()
    out = []
    for r in meta if isinstance(meta, list) else []:
        if not isinstance(r, dict): continue
        kind = r.get("type")
        if kind == "episode" and r.get("grandparentTitle"):
            title = str(r["grandparentTitle"])
            if isinstance(r.get("parentIndex"), int) and isinstance(r.get("index"), int): title += " S%02dE%02d" % (r["parentIndex"], r["index"])
        elif kind == "season" and r.get("parentTitle"):
            title = str(r["parentTitle"]) + (" S%02d" % r["index"] if isinstance(r.get("index"), int) else "")
        else:
            title = str(r.get("title") or "").strip()
        if not title: continue
        try: days = (today - dt.datetime.fromtimestamp(int(r.get("addedAt"))).date()).days
        except (TypeError, ValueError): continue
        out.append({"title": title, "when": "today" if days <= 0 else "yesterday" if days == 1 else "%d days ago" % days, "_t": int(r["addedAt"])})
    out.sort(key=lambda x: -x["_t"])
    return [{"title": x["title"], "when": x["when"]} for x in out[:MAX_PLEX]]


# ---------------------------------------------------------------- the sources
class Media:
    def __init__(self, cfg, http=http, clock=time.time, ttl=60, log=lambda *a: None):
        self.svc, self.http, self.clock, self.ttl, self.log = (cfg or {}).get("services", {}), http, clock, ttl, log
        self.lock = threading.Lock()
        self.cache, self.cache_at = None, 0.0
        self.good, self.clean, self.cookie = {}, {}, ""          # good[source] = (value, time of success)

    def _json(self, method, url, headers, post=None):
        code, body, _ = self.http(method, url, headers, post)
        if code in (401, 403): raise Rejected()
        if code != 200: raise RuntimeError("HTTP %d" % code)
        return json.loads(body.decode("utf-8", "replace"))

    def _arr(self, name, kind):
        c = self.svc[name]; h = {"X-Api-Key": c["key"], "Accept": "application/json"}; base = c["url"]
        q = "page=1&pageSize=%d&sortKey=%s&sortDirection=descending&monitored=true" % (200 if kind == "tv" else 100, "airDateUtc" if kind == "tv" else "added")
        wanted = self._json("GET", base + "/api/v3/wanted/missing?" + q + ("&includeSeries=true" if kind == "tv" else ""), h)
        try: searching = parse_arr_commands(self._json("GET", base + "/api/v3/command", h))
        except (Rejected, RuntimeError, OSError, ValueError): searching = set()
        try:
            qjs = self._json("GET", base + "/api/v3/queue?page=1&pageSize=200&" + ("includeSeries=true&includeEpisode=true" if kind == "tv" else "includeMovie=true"), h)
        except (Rejected, RuntimeError, OSError, ValueError): qjs = None
        self.clean[name] = parse_arr_queue(qjs) if qjs else {}
        return parse_arr_wanted(wanted, kind, searching, parse_arr_queued_ids(qjs, kind))

    def _qbit_login(self, c):
        form = urllib.parse.urlencode({"username": c["user"], "password": c["password"]}).encode()
        code, body, hdr = self.http("POST", c["url"] + "/api/v2/auth/login", {"Referer": c["url"], "Content-Type": "application/x-www-form-urlencoded"}, form)
        if code in (401, 403) or body.strip() == b"Fails.": raise Rejected()       # old versions answer 200 "Ok." / "Fails."; qBittorrent 5.x answers 204 with no body
        if not 200 <= code < 300: raise RuntimeError("HTTP %d" % code)
        sc = next((v for k, v in hdr.items() if k.lower() == "set-cookie"), "")
        self.cookie = sc.split(";")[0] if sc else ""

    def _qbit(self):
        c = self.svc["qbittorrent"]
        for attempt in (0, 1):
            if not self.cookie: self._qbit_login(c)
            try:
                tor = self._json("GET", c["url"] + "/api/v2/torrents/info?filter=downloading", {"Cookie": self.cookie, "Referer": c["url"], "Accept": "application/json"})
                break
            except Rejected:
                self.cookie = ""
                if attempt: raise
        clean = {}
        for d in self.clean.values(): clean.update(d)
        return parse_qbit(tor, clean)

    def _plex(self):
        c = self.svc["plex"]
        js = self._json("GET", c["url"] + "/library/recentlyAdded?X-Plex-Container-Start=0&X-Plex-Container-Size=40", {"X-Plex-Token": c["token"], "Accept": "application/json"})
        return parse_plex_recent(js, self.clock())

    def _run(self, name, fn, errors):
        try:
            self.good[name] = (fn(), self.clock())
        except Rejected: errors[name] = "rejected"
        except (RuntimeError, OSError, ValueError, KeyError) as e:
            errors[name] = "not reachable"; self.log("media %s: %s" % (name, type(e).__name__))

    def snapshot(self):
        with self.lock:
            now = self.clock()
            if self.cache is not None and now - self.cache_at < self.ttl: return self.cache
            errors = {}
            if "sonarr" in self.svc: self._run("sonarr", lambda: self._arr("sonarr", "tv"), errors)
            if "radarr" in self.svc: self._run("radarr", lambda: self._arr("radarr", "movie"), errors)
            if "qbittorrent" in self.svc: self._run("qbittorrent", self._qbit, errors)
            if "plex" in self.svc: self._run("plex", self._plex, errors)
            parts = [self.good[n][0] for n in ("sonarr", "radarr") if n in self.good]
            out = {"t": int(now),
                   "looking": [x for p in parts for x in p][:MAX_LOOKING] if parts else None,
                   "downloading": self.good["qbittorrent"][0] if "qbittorrent" in self.good else None,
                   "plex": self.good["plex"][0] if "plex" in self.good else None,
                   "errors": errors,
                   "ages": {n: int(now - v[1]) for n, v in self.good.items()}}
            self.cache, self.cache_at = out, now
            return out
