"""Next trains from a station, for the Trains page. Standard library only.

Source: the Rail Data Marketplace "Live Departure Board" product (free; register at raildata.org.uk, subscribe, copy the Consumer key and the
endpoint URL from the product's Specification tab). It answers a station-board request with JSON; the key goes in an `x-apikey` header.
The reply shape is read tolerantly (the LDBWS JSON with or without a GetStationBoardResult wrapper), because this module was written from
public descriptions and mock replies, NOT yet checked against the live service: after setting it up, compare `curl .../trains` with
tools/voice/test_trains.py.

It only fetches while the clock asks (the answer is cached `ttl` seconds), never faster than once every 45 s, and backs off for 60 s after
a failure or a 429, because the service rate-limits ("spike arrest").

  TRAINS_URL      the board endpoint with {crs} where the station code goes (https only), e.g. https://.../GetDepartureBoard/{crs}
  TRAINS_APIKEY   the Consumer key (a secret: keep it in the env file on the Dell, never in git, never printed)
  TRAINS_CRS      the station's three-letter code
  TRAINS_ROWS     services to show, default 6
  TRAINS_QUERY    extra query string, default numRows={rows}   (use {rows} for the number requested)
  TRAINS_TO       optional: only services going to one of these destination codes (comma separated), e.g. SOU,SOA
"""
import json, re, threading, time, urllib.error, urllib.request

UA = "clock-trains/1"
DEFAULT_ROWS = 6
BACKOFF_S = 60
MIN_GAP_S = 45


def http_json(url, headers, timeout=12):
    h = dict(headers); h["User-Agent"] = UA; h["Accept"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _clean(t, n):
    t = re.sub(r"<[^>]*>", "", str(t or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n]


def _mins(hhmm):
    m = re.match(r"^(\d{1,2}):(\d{2})$", str(hhmm or "").strip())
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def _late_by(std, etd):
    a, b = _mins(std), _mins(etd)
    if a is None or b is None: return None
    d = b - a
    if d < -720: d += 1440          # crossed midnight
    if d > 720: d -= 1440
    return d


def _dest(s):
    d = s.get("destination")
    if isinstance(d, list) and d and isinstance(d[0], dict):
        names = [_clean(x.get("locationName"), 40) for x in d if x.get("locationName")]
        crss = [str(x.get("crs") or "").upper() for x in d]
        via = _clean(d[0].get("via"), 40)
        return (" & ".join(names) + ((" " + via) if via and len(names) == 1 else "")).strip(), crss
    if isinstance(d, dict):
        return _clean(d.get("locationName"), 40), [str(d.get("crs") or "").upper()]
    return _clean(s.get("destinationName") or d, 40), []


def normalise(raw, rows=DEFAULT_ROWS, to_crs=None):
    """Board JSON -> {"station": {...}, "svc": [...], "msg": [...]}; raises ValueError when there is no board in it."""
    if not isinstance(raw, dict): raise ValueError("not a board")
    board = raw.get("GetStationBoardResult") or raw.get("getStationBoardResult") or raw
    if not isinstance(board, dict): raise ValueError("not a board")
    services = board.get("trainServices")
    if services is None: services = board.get("services")
    if services is None:
        if "locationName" in board or "generatedAt" in board or "crs" in board: services = []         # a board with nothing due
        else: raise ValueError("no board in the reply")
    out = []
    for s in services:
        if not isinstance(s, dict): continue
        dest, crss = _dest(s)
        if to_crs and not (set(crss) & to_crs): continue
        std, etd = _clean(s.get("std") or s.get("scheduledTime"), 5), _clean(s.get("etd") or s.get("expectedTime"), 12)
        cancelled = bool(s.get("isCancelled")) or etd.lower() == "cancelled"
        state, late = "ontime", 0
        if cancelled: state = "cancelled"
        elif etd.lower() in ("on time", ""): state = "ontime"
        elif etd.lower() == "delayed": state = "delayed"
        else:
            late = _late_by(std, etd)
            if late is None: state = "delayed"
            elif late <= 0: state, late = "ontime", 0
            else: state = "late"
        plat = _clean(s.get("platform"), 4)
        why = _clean(s.get("cancelReason") if cancelled else s.get("delayReason"), 120)
        item = {"id": _clean(s.get("serviceID") or s.get("serviceIdUrlSafe") or (std + dest), 40), "std": std, "state": state, "to": dest,
                "plat": plat, "op": _clean(s.get("operator"), 30)}
        if state == "late": item["late"] = late; item["etd"] = etd
        if why: item["why"] = why
        ln = s.get("length")
        if isinstance(ln, (int, float)) and not isinstance(ln, bool) and ln > 0: item["len"] = int(ln)
        out.append(item)
    msgs = []
    for m in (board.get("nrccMessages") or []):
        t = _clean(m.get("value") if isinstance(m, dict) else m, 200)
        if t: msgs.append(t)
    return {"station": {"name": _clean(board.get("locationName"), 40), "crs": _clean(board.get("crs"), 3).upper()}, "svc": out[:rows], "msg": msgs[:2]}


class Trains:
    def __init__(self, url, apikey, crs, rows=DEFAULT_ROWS, query="numRows={rows}", to_crs=None, fetch=http_json, ttl=MIN_GAP_S,
                 log=lambda *a: None, now=time.time):
        self.url_t, self.apikey, self.crs = url, apikey, crs.upper()
        self.rows, self.query, self.to_crs = int(rows), query, set(to_crs or [])
        self.fetch, self.ttl, self.log, self.now = fetch, max(ttl, MIN_GAP_S) if fetch is http_json else ttl, log, now
        self.lock = threading.Lock()
        self.snap, self.snap_at, self.fail_until, self.last_error = None, 0.0, 0.0, ""
        self.supports_schedule = True
        self.qsnap, self.qsnap_at = None, 0.0               # the timetable-only view (outside the active hours): refreshed rarely

    def _url(self):
        n = self.rows * 3 if self.to_crs else self.rows           # ask for more when a filter will drop some
        u = self.url_t.replace("{crs}", self.crs).replace("{rows}", str(n))
        q = self.query.replace("{rows}", str(n)).strip().lstrip("?&")
        if q: u += ("&" if "?" in u else "?") + q
        return u

    def snapshot(self, quiet=False):
        """quiet=True: outside the active hours: the board as a plain timetable (no status, platforms or reasons), refreshed at most every 30 minutes."""
        if quiet:
            with self.lock:
                t = self.now()
                if self.qsnap is None or (t - self.qsnap_at >= 1800 and t >= self.fail_until):
                    try:
                        b = normalise(self.fetch(self._url(), {"x-apikey": self.apikey}), self.rows, self.to_crs or None)
                        b["svc"] = [{"id": x["id"], "std": x["std"], "to": x["to"], "op": x.get("op", ""), "state": "sched", "plat": ""} for x in b["svc"]]
                        self.qsnap, self.qsnap_at = b, t
                    except Exception as e:
                        self.fail_until = t + BACKOFF_S
                        self.log("trains: %s" % (("HTTP %d" % e.code) if isinstance(e, urllib.error.HTTPError) else type(e).__name__))
                        if self.qsnap is None: raise RuntimeError("departures not reachable")
                out = dict(self.qsnap); out["t"] = int(self.qsnap_at); out["since"] = round(max(0.0, t - self.qsnap_at), 1)
                return out
        with self.lock:
            t = self.now()
            fresh = self.snap is not None and t - self.snap_at < self.ttl
            if not fresh and t >= self.fail_until:
                try:
                    board = normalise(self.fetch(self._url(), {"x-apikey": self.apikey}), self.rows, self.to_crs or None)
                    self.snap, self.snap_at, self.last_error = board, t, ""
                except urllib.error.HTTPError as e:
                    self.fail_until = t + BACKOFF_S
                    self.last_error = "rate limited" if e.code == 429 else "departures service refused (HTTP %d)" % e.code
                    self.log("trains: HTTP %d" % e.code)
                except Exception as e:
                    self.fail_until = t + BACKOFF_S
                    self.last_error = "departures not reachable"
                    self.log("trains: %s" % type(e).__name__)           # never the message: a URL in it could carry more than we want in a log
            if self.snap is None: raise RuntimeError(self.last_error or "no departures yet")
            out = dict(self.snap); out["t"] = int(self.snap_at); out["since"] = round(max(0.0, t - self.snap_at), 1)
            if self.last_error: out["error"] = self.last_error; out["stale"] = True
            return out


def from_env(env, log=lambda *a: None):
    """A Trains from TRAINS_* variables, or None. Unset is silent; set but unusable says why in the log (never the key)."""
    url, key, crs = str(env.get("TRAINS_URL", "")).strip(), str(env.get("TRAINS_APIKEY", "")).strip(), str(env.get("TRAINS_CRS", "")).strip()
    if not (url or key or crs): return None
    problems = []
    if not url.startswith("https://"): problems.append("TRAINS_URL must be an https:// address")
    elif "{crs}" not in url: problems.append("TRAINS_URL must contain {crs}")
    if len(key) < 8: problems.append("TRAINS_APIKEY is missing or too short")
    if not re.match(r"^[A-Za-z]{3}$", crs): problems.append("TRAINS_CRS must be three letters")
    if problems:
        log("trains OFF: " + "; ".join(problems)); return None
    rows = int(env.get("TRAINS_ROWS", "") or DEFAULT_ROWS)
    to = [x.strip().upper() for x in str(env.get("TRAINS_TO", "")).split(",") if re.match(r"^[A-Za-z]{3}$", x.strip())]
    return Trains(url, key, crs, rows=max(1, min(12, rows)), query=env.get("TRAINS_QUERY", "numRows={rows}") or "numRows={rows}", to_crs=to, log=log)
