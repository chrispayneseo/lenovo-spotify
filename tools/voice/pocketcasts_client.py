"""Read-only Pocket Casts lists for the clock's Podcasts page (runs on the Dell, standard library only).

Pocket Casts has NO official public API. This uses the same unofficial endpoints the community clients use (api.pocketcasts.com:
login with email + password gives a bearer token; /user/in_progress, /up_next/list, /user/podcast/list, /user/episode). It can break
whenever Pocket Casts changes them. It only READS: it never marks anything played, never changes Up Next, never plays anything.
The login stays on the Dell (environment variables); the clock only ever sees titles, show names, cover URLs and progress.
"""
import json, time, urllib.error, urllib.parse, urllib.request

API = "https://api.pocketcasts.com"
ART = "https://static.pocketcasts.com/discover/images/280/%s.jpg"
MAX_ROWS = 4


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
    def __init__(self, email, password, http=default_http, ttl=90, now=time.time):
        self.email, self.password, self.http, self.ttl, self.now = email, password, http, ttl, now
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

    def _build(self):
        shows = {}
        try:
            for p in self._post("/user/podcast/list").get("podcasts", []):
                shows[p.get("uuid")] = p.get("title", "")
        except Exception:
            pass                                               # show names are a nicety
        prog = []
        for e in self._post("/user/in_progress").get("episodes", []):
            if e.get("playingStatus") == 3:
                continue
            dur, pos = _num(e.get("duration")), _num(e.get("playedUpTo"))
            prog.append({"id": e.get("uuid", ""), "title": e.get("title", ""), "show": e.get("podcastTitle") or shows.get(e.get("podcastUuid"), ""),
                         "art": ART % e["podcastUuid"] if e.get("podcastUuid") else "", "pos": pos, "dur": dur})
        raw = self._post("/up_next/list").get("episodes", [])
        if isinstance(raw, dict):
            raw = [dict(v, uuid=k) for k, v in raw.items()]
        nxt = []
        seen = set(e["id"] for e in prog[:MAX_ROWS])        # the episode being listened to also sits at the top of Up Next: show it once
        for e in [x for x in raw if x.get("uuid") not in seen][:MAX_ROWS]:
            if not e.get("title"):
                try:
                    e = dict(self._post("/user/episode", {"uuid": e.get("uuid")}), **{"uuid": e.get("uuid")})
                except Exception:
                    continue
            pu = e.get("podcast") or e.get("podcastUuid") or ""
            nxt.append({"id": e.get("uuid", ""), "title": e.get("title", ""), "show": shows.get(pu, ""), "art": ART % pu if pu else ""})
        return {"updated": int(self.now()), "inProgress": prog[:MAX_ROWS], "upNext": nxt}


def _num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0
