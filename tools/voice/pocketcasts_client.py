"""Pocket Casts lists and progress for the clock's Podcasts page and player (runs on the Dell, standard library only).

Pocket Casts has NO official public API. This uses the same unofficial endpoints the community clients use (api.pocketcasts.com:
login with email + password gives a bearer token; /user/in_progress, /up_next/list, /user/podcast/list, /user/episode). It can break
whenever Pocket Casts changes them. It READS your lists, and writes only what a Pocket Casts app writes while you listen: the position of the episode playing on the clock,
"played" when it ends, and removal of a finished episode from Up Next (POCKETCASTS_WRITE=0 on the Dell turns the writes off).
The login stays on the Dell (environment variables); the clock only ever sees titles, show names, cover URLs and progress.
"""
import datetime, json, re, time, urllib.error, urllib.parse, urllib.request

API = "https://api.pocketcasts.com"
ART = "https://static.pocketcasts.com/discover/images/280/%s.jpg"
MAX_ROWS = 4
MAX_QUEUE = 20
MAX_NEW = 12                # new releases kept for the Podcasts page
NEW_DAYS = 14               # ... released in the last two weeks
UUID = re.compile(r"^[0-9a-fA-F-]{8,40}$")


def default_http(method, url, headers, body):
    """Returns (status, parsed json or None)."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, None


class NotConfigured(Exception):
    pass


class PocketCasts:
    def __init__(self, email, password, http=default_http, ttl=90, now=time.time, write=True):
        self.email, self.password, self.http, self.ttl, self.now, self.write = email, password, http, ttl, now, write
        self.token = None
        self.snap = None
        self.snap_at = 0

    def configured(self):
        return bool(self.email and self.password)

    def _login(self):
        form = urllib.parse.urlencode({"email": self.email, "password": self.password}).encode()
        st, data = self.http("POST", API + "/user/login", {"Content-Type": "application/x-www-form-urlencoded"}, form)
        if st != 200 or not (data or {}).get("token"):        # some versions want JSON
            st, data = self.http("POST", API + "/user/login", {"Content-Type": "application/json"}, json.dumps({"email": self.email, "password": self.password, "scope": "webplayer"}).encode())
        if st != 200 or not (data or {}).get("token"):
            raise RuntimeError("Pocket Casts login failed (%s)" % st)
        self.token = data["token"]

    def _post(self, path, payload=None, retry=True):
        if not self.token:
            self._login()
        st, data = self.http("POST", API + path, {"Authorization": "Bearer " + self.token, "Content-Type": "application/json"}, json.dumps(payload or {}).encode())
        if st in (401, 403) and retry:
            self.token = None
            return self._post(path, payload, retry=False)
        if st != 200:
            raise RuntimeError("Pocket Casts %s failed (%s)" % (path, st))
        return data or {}

    def snapshot(self):
        """Cached for `ttl` seconds. If a refresh fails, the previous snapshot is returned with an 'error' note."""
        if not self.configured():
            raise NotConfigured()
        if self.snap and self.now() - self.snap_at < self.ttl:
            return self.snap
        try:
            self.snap = self._build()
            self.snap_at = self.now()
        except Exception as e:
            if self.snap:
                return dict(self.snap, error=str(e))
            raise
        return self.snap

    def _shows(self, force=False):
        """uuid -> show name for your subscriptions (a nicety: failures give an empty map). Cached for 30 minutes."""
        if not force and getattr(self, "_shows_at", 0) and self.now() - self._shows_at < 1800:
            return self._shows_map
        m = {}
        try:
            for p in self._post("/user/podcast/list").get("podcasts", []):
                m[p.get("uuid")] = p.get("title", "")
            self._shows_map, self._shows_at = m, self.now()
        except Exception:
            m = getattr(self, "_shows_map", {})
        return m

    def phone_head(self):
        """The episode at the top of Up Next (the one loaded in a Pocket Casts app) with its saved position, or None. Two light calls."""
        raw = self._post("/up_next/list").get("episodes", [])
        if isinstance(raw, dict):
            raw = [dict(v, uuid=k) for k, v in raw.items()]
        if not raw:
            return None
        e = raw[0]
        if not e.get("title"):
            try:
                e = dict(self._post("/user/episode", {"uuid": e.get("uuid")}), **{"uuid": e.get("uuid")})
            except Exception:
                return None
        pu = e.get("podcast") or e.get("podcastUuid") or ""
        pos = dur = 0
        for x in self._post("/user/in_progress").get("episodes", []):
            if x.get("uuid") == e.get("uuid"):
                pos, dur = _num(x.get("playedUpTo")), _num(x.get("duration"))
                break
        return {"id": e.get("uuid", ""), "title": e.get("title", ""), "podcast": pu, "show": self._shows().get(pu, ""), "art": ART % pu if pu else "",
                "pos": pos, "dur": dur}

    def _build(self):
        shows = self._shows(force=True)
        prog = []
        for e in self._post("/user/in_progress").get("episodes", []):
            if e.get("playingStatus") == 3:
                continue
            dur, pos = _num(e.get("duration")), _num(e.get("playedUpTo"))
            prog.append({"id": e.get("uuid", ""), "title": e.get("title", ""), "show": e.get("podcastTitle") or shows.get(e.get("podcastUuid"), ""),
                         "art": ART % e["podcastUuid"] if e.get("podcastUuid") else "", "pos": pos, "dur": dur,
                         "podcast": e.get("podcastUuid") or "", "url": e.get("url") or ""})
        raw = self._post("/up_next/list").get("episodes", [])
        if isinstance(raw, dict):
            raw = [dict(v, uuid=k) for k, v in raw.items()]
        nxt = []
        seen = set(e["id"] for e in prog[:MAX_ROWS])        # the episode being listened to also sits at the top of Up Next: show it once
        for e in [x for x in raw if x.get("uuid") not in seen][:MAX_QUEUE]:
            if not e.get("title") and len(nxt) < MAX_ROWS:
                try:
                    e = dict(self._post("/user/episode", {"uuid": e.get("uuid")}), **{"uuid": e.get("uuid")})
                except Exception:
                    continue
            if not e.get("title"):
                continue
            pu = e.get("podcast") or e.get("podcastUuid") or ""
            nxt.append({"id": e.get("uuid", ""), "title": e.get("title", ""), "show": shows.get(pu, ""), "art": ART % pu if pu else "",
                        "podcast": pu, "url": e.get("url") or ""})
        return {"updated": int(self.now()), "inProgress": prog[:MAX_ROWS], "upNext": nxt[:MAX_ROWS], "queue": nxt,
                "latest": self._latest(shows, prog), **self._new_releases(shows)}

    def _latest(self, shows, prog):
        """The episode you listened to last: first item of the history, else the newest unfinished one. None when there is nothing."""
        try:
            hist = self._post("/user/history").get("episodes", [])
            if isinstance(hist, dict):
                hist = list(hist.values())
        except Exception:
            hist = []
        if hist:
            h = hist[0]
            pu = h.get("podcastUuid") or h.get("podcast") or ""
            return {"id": h.get("uuid", ""), "title": h.get("title", ""), "show": h.get("podcastTitle") or shows.get(pu, ""),
                    "art": ART % pu if pu else "", "podcast": pu, "pos": _num(h.get("playedUpTo")), "dur": _num(h.get("duration")),
                    "finished": h.get("playingStatus") == 3}
        if prog:
            e = prog[0]
            return {"id": e["id"], "title": e["title"], "show": e["show"], "art": e["art"], "podcast": e["podcast"], "pos": e["pos"], "dur": e["dur"], "finished": False}
        return None

    def _new_releases(self, shows):
        """Unplayed episodes from your subscriptions released in the last NEW_DAYS days, newest first. new is None (not []) when the route fails."""
        try:
            rel = self._post("/user/new_releases").get("episodes", [])
            if isinstance(rel, dict):
                rel = [dict(v, uuid=k) for k, v in rel.items()]
            now, rows = self.now(), []
            for e in rel:
                if e.get("playingStatus") == 3:
                    continue
                pub = _epoch(e.get("published"))
                if pub and now - pub > NEW_DAYS * 86400:
                    continue
                pu = e.get("podcastUuid") or e.get("podcast") or ""
                rows.append({"id": e.get("uuid", ""), "title": e.get("title", ""), "show": e.get("podcastTitle") or shows.get(pu, ""),
                             "art": ART % pu if pu else "", "podcast": pu, "published": pub, "dur": _num(e.get("duration"))})
            rows.sort(key=lambda r: -r["published"])          # an unparsable date (0) sorts last but is not dropped
            return {"new": rows[:MAX_NEW], "newError": None}
        except Exception as ex:
            return {"new": None, "newError": (str(ex) or ex.__class__.__name__)[:120]}

    # ---- what the clock may change (the same things a Pocket Casts app writes while you listen) ----
    def episode_url(self, uuid):
        if not UUID.match(uuid or ""):
            raise ValueError("bad episode id")
        e = self._post("/user/episode", {"uuid": uuid})
        return {"url": e.get("url") or "", "podcast": e.get("podcastUuid") or ""}

    def progress(self, podcast, episode, position):
        if not self.write:
            return False
        self._check(podcast, episode)
        self._post("/sync/update_episode", {"uuid": episode, "podcast": podcast, "status": 2, "position": str(max(0, min(int(position), 86400)))})
        self.snap_at = 0
        return True

    def finished(self, podcast, episode):
        if not self.write:
            return False
        self._check(podcast, episode)
        self._post("/sync/update_episode", {"uuid": episode, "podcast": podcast, "status": 3})
        try:
            self._post("/up_next/remove", {"version": 2, "uuids": [episode]})
        except Exception:
            pass
        self.snap_at = 0
        return True

    @staticmethod
    def _check(podcast, episode):
        if not (UUID.match(podcast or "") and UUID.match(episode or "")):
            raise ValueError("bad id")


def _epoch(v):
    """Seconds since 1970 from a number or an ISO 8601 string (Z or an offset); 0 when it cannot be read."""
    if isinstance(v, (int, float)):
        return int(v) if v > 0 else 0
    if isinstance(v, str):
        try:
            return max(0, int(float(v)))
        except ValueError:
            pass
        try:
            d = datetime.datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=datetime.timezone.utc)
            return int(d.timestamp())
        except ValueError:
            return 0
    return 0


def _num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0
