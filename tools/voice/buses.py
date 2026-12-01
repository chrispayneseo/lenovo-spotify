"""Next buses at one to three stops, for the Departures page. Standard library only.

Two ways to ask, chosen by BUSES_FORMAT:
 - siri (default): a SIRI Stop Monitoring service (the standard bus real-time interface; Traveline's NextBuses API is one, now said to be run
   by TransportAPI): the Dell POSTs a small XML request naming the stop (by its ATCO code) and reads the XML reply.
 - json: TransportAPI's ordinary live-bus JSON API, one GET per stop, the address containing {atco} where the stop code goes, e.g.
   https://transportapi.com/v3/uk/bus/stop/{atco}/live.json  with BUSES_QUERY=app_id=...&app_key=...&group=no&nextbuses=yes
   (written from memory of how other projects use it: the field names are read tolerantly, NOT yet checked against the live service).
For siri: The reply is read by element
NAME, ignoring namespaces, because this was written from the SIRI standard and mock replies, NOT yet checked against the live service:
after setting it up, compare `curl .../buses` with tools/voice/test_buses.py. The exact URL and the way you log in come from the provider's
documentation; both are settings below, never in the source.

Requests are rationed: the answer is cached `ttl` seconds (default 180), it is only fetched while the clock is looking, and a hard daily cap
(default 25 requests, because TransportAPI's free plan allows 30 a day; kept in a small file so a restart does not reset it) stops the service
from ever running up a bill; when the cap is reached the last answer is served (buses that have already left are dropped), marked stale.
Credentials and the URL are never logged or served. Each refresh costs one request PER STOP.

  BUSES_URL           the service address (https only); for BUSES_FORMAT=json it must contain {atco}
  BUSES_FORMAT        siri (default) or json
  BUSES_STOPS         ATCO codes, comma separated, up to 3; optionally Label=ATCO to name a stop, e.g. Market=1900HA100230,1900HA100229
  BUSES_USER, BUSES_PASS   HTTP basic login (also used as the SIRI RequestorRef unless BUSES_REQUESTOR is set)
  BUSES_APIKEY        instead of a login: a key sent in the header named by BUSES_APIKEY_HEADER (default x-apikey)
  BUSES_APP_ID, BUSES_APP_KEY   TransportAPI's two credentials, sent in the X-App-Id / X-App-Key headers (preferred: they stay out of the URL)
  BUSES_QUERY         query-string text added to the URL: other options (live=true&limit=10) or, instead of the headers, app_id=...&app_key=...
  BUSES_DAILY_CAP     requests per day, default 25 (raise it only if your plan allows more)
  BUSES_TTL           seconds between fetches per stop, default 180 (not below 30)
  BUSES_STATE         file for the daily counter, default ~/work/clock-voice/buses-hits.json
"""
import base64, datetime, json, os, re, threading, time, urllib.error, urllib.request, xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

UA = "clock-buses/1"
BACKOFF_S = 60
MAX_STOPS = 3
MAX_ROWS = 5
_ATCO = re.compile(r"^[0-9A-Za-z]{8,14}$")
_TIME = re.compile(r"^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.\d+)?(Z|[+-]\d\d:?\d\d)?$")


def http_post_xml(url, body, headers, timeout=15):
    """POST the SIRI request; with body None it is a plain GET (the json format)."""
    h = dict(headers); h["User-Agent"] = UA; h["Accept"] = "text/xml, application/xml, application/json"
    if body is not None: h["Content-Type"] = "text/xml; charset=utf-8"
    with urllib.request.urlopen(urllib.request.Request(url, data=body.encode("utf-8") if isinstance(body, str) else body, headers=h, method="POST" if body is not None else "GET"), timeout=timeout) as r:
        return r.read(2 * 1024 * 1024)


def build_request(atco, requestor, now, visits=8, preview="PT3H"):
    """The SIRI-SM request in the shape TransportAPI documents for POST /nextbuses (namespace http://www.siri.org.uk/, optional visit limit and preview window)."""
    ts = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Siri version="1.0" xmlns="http://www.siri.org.uk/"><ServiceRequest>'
            "<RequestTimestamp>%s</RequestTimestamp><RequestorRef>%s</RequestorRef>"
            '<StopMonitoringRequest version="1.0"><RequestTimestamp>%s</RequestTimestamp><MessageIdentifier>1</MessageIdentifier>'
            "<MonitoringRef>%s</MonitoringRef><MaximumStopVisits>%d</MaximumStopVisits><PreviewInterval>%s</PreviewInterval>"
            "</StopMonitoringRequest></ServiceRequest></Siri>") % (ts, escape(requestor), ts, escape(atco), int(visits), escape(preview))


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child_text(el, *names):
    """Text of the first descendant whose local name is one of `names` (in the order given), or ''."""
    for name in names:
        for e in el.iter():
            if _local(e.tag) == name and (e.text or "").strip():
                return e.text.strip()
    return ""


def parse_time(s):
    m = _TIME.match(str(s or "").strip())
    if not m: return None
    y, mo, d, h, mi, se, tz = m.groups()
    if tz in (None, "Z"): off = datetime.timezone.utc if tz == "Z" else None
    else:
        sign = 1 if tz[0] == "+" else -1; t = tz[1:].replace(":", "")
        off = datetime.timezone(sign * datetime.timedelta(hours=int(t[:2]), minutes=int(t[2:])))
    try: dt = datetime.datetime(int(y), int(mo), int(d), int(h), int(mi), int(se), tzinfo=off)
    except ValueError: return None
    return dt.timestamp()                     # a time with no zone is taken as the Dell's local time


def parse_visits(xml_bytes, now):
    """SIRI Stop Monitoring reply -> (stop name or '', [service dicts sorted by time]); raises ValueError when it is not a SIRI reply."""
    head = xml_bytes[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in head or b"<!doctype" in xml_bytes.lower() or b"<!entity" in xml_bytes.lower():
        raise ValueError("refused: reply contains a DTD")
    try: root = ET.fromstring(xml_bytes)
    except ET.ParseError: raise ValueError("not XML")
    if _local(root.tag) != "Siri" and not any(_local(e.tag) in ("StopMonitoringDelivery", "ServiceDelivery") for e in root.iter()):
        raise ValueError("not a SIRI reply")
    stop_name, out = "", []
    for visit in (e for e in root.iter() if _local(e.tag) == "MonitoredStopVisit"):
        mvj = next((e for e in visit.iter() if _local(e.tag) == "MonitoredVehicleJourney"), visit)
        call = next((e for e in mvj.iter() if _local(e.tag) == "MonitoredCall"), mvj)
        if not stop_name: stop_name = re.sub(r"\s+", " ", _child_text(call, "StopPointName"))[:40]
        aimed = parse_time(_child_text(call, "AimedDepartureTime", "AimedArrivalTime"))
        expd = parse_time(_child_text(call, "ExpectedDepartureTime", "ExpectedArrivalTime"))
        when = expd if expd is not None else aimed
        if when is None: continue
        if when < now - 60: continue                                                  # already gone
        line = re.sub(r"\s+", " ", _child_text(mvj, "PublishedLineName", "LineName", "LineRef"))[:8]
        dest = re.sub(r"\s+", " ", _child_text(mvj, "DestinationName", "DestinationDisplay", "DirectionName"))[:40]
        mon = _child_text(mvj, "Monitored").lower()
        # a reply with a Monitored flag is believed; one without (TransportAPI's) counts as live only when the expected time differs from the
        # timetable, because "expected = aimed" cannot tell a tracked bus from a timetable fallback (an on-time live bus then shows its clock time)
        monitored = (mon == "true") if mon else (expd is not None and aimed is not None and abs(expd - aimed) >= 30)
        cancelled = _child_text(visit, "Cancellation").lower() == "true"
        live = monitored and expd is not None and not cancelled
        item = {"line": line or "?", "to": dest, "at": datetime.datetime.fromtimestamp(when).strftime("%H:%M"), "live": live,
                "min": max(0, int(round((when - now) / 60.0))) if live else None, "state": "cancelled" if cancelled else "ontime", "_w": when}
        if live and aimed is not None and expd - aimed >= 120:
            item["state"] = "late"; item["late"] = int(round((expd - aimed) / 60.0))
        out.append(item)
    out.sort(key=lambda x: x["_w"])
    return stop_name, out


def _clock_to_ts(date, hhmm, now):
    """'2026-11-30' (or '') and '12:07' -> a timestamp in the Dell's local time; with no date, today, or tomorrow if that is long past."""
    m = re.match(r"^(\d{1,2}):(\d{2})", str(hhmm or "").strip())
    if not m: return None
    try:
        if re.match(r"^\d{4}-\d\d-\d\d$", str(date or "")):
            y, mo, d = (int(x) for x in str(date).split("-"))
        else:
            lt = time.localtime(now); y, mo, d = lt.tm_year, lt.tm_mon, lt.tm_mday
        ts = time.mktime((y, mo, d, int(m.group(1)), int(m.group(2)), 0, 0, 0, -1))
    except (ValueError, OverflowError): return None
    if not date and ts < now - 6 * 3600: ts += 86400
    return ts


def parse_json(raw, now, sched=False):
    """TransportAPI live-bus JSON -> (stop name or '', [service dicts sorted by time]); raises ValueError when it has no departures."""
    try: d = json.loads(raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else raw)
    except ValueError: raise ValueError("not JSON")
    if not isinstance(d, dict) or "departures" not in d: raise ValueError("no departures in the reply")
    deps = d["departures"]
    if isinstance(deps, dict): deps = [x for v in deps.values() if isinstance(v, list) for x in v]
    if not isinstance(deps, list): raise ValueError("no departures in the reply")
    out = []
    for it in deps:
        if not isinstance(it, dict): continue
        ad = ((it.get("aimed") or {}).get("departure") or {}) if isinstance(it.get("aimed"), dict) else {}
        ed = ((it.get("expected") or {}).get("departure") or {}) if isinstance(it.get("expected"), dict) else {}
        date = it.get("expected_departure_date") or ed.get("date") or it.get("date") or it.get("aimed_departure_date") or ad.get("date") or ""
        aimed = _clock_to_ts(it.get("aimed_departure_date") or ad.get("date") or it.get("date") or date, it.get("aimed_departure_time") or ad.get("time"), now)
        expd = _clock_to_ts(date, it.get("expected_departure_time") or ed.get("time"), now)       # NOT best_departure_estimate: it repeats the timetable time when nothing is predicted
        when = expd if expd is not None else aimed
        if when is None or when < now - 60: continue
        stt = it.get("status")
        if isinstance(stt, dict): cancelled = bool((stt.get("cancellation") or {}).get("value")) if isinstance(stt.get("cancellation"), dict) else bool(stt.get("cancelled"))
        else: cancelled = "cancel" in str(stt or "").lower()
        cancelled = cancelled or bool(it.get("cancelled"))
        # Live = the service gave an expected time. (Checked against a real reply: "source" was "tnds, Vix" for EVERY departure, including ones with
        # no expected time at all, so the source text says nothing about whether a bus is being tracked; a missing expected time does.)
        live = expd is not None and not cancelled and not sched              # sched: timetable-only view, whatever the reply says
        item = {"line": re.sub(r"\s+", " ", str(it.get("line_name") or it.get("line") or "?"))[:8], "to": re.sub(r"\s+", " ", str(it.get("direction") or it.get("destination") or ""))[:40],
                "at": time.strftime("%H:%M", time.localtime(when)), "live": live, "min": max(0, int(round((when - now) / 60.0))) if live else None,
                "state": "cancelled" if cancelled else "ontime", "_w": when}
        if live and aimed is not None and expd - aimed >= 120: item["state"] = "late"; item["late"] = int(round((expd - aimed) / 60.0))
        out.append(item)
    out.sort(key=lambda x: x["_w"])
    return re.sub(r"\s+", " ", str(d.get("stop_name") or d.get("name") or ""))[:40], out


class Budget:
    """Requests per calendar day, kept in a small file so a restart does not reset it."""
    def __init__(self, path, cap, now=time.time):
        self.path, self.cap, self.now = path, int(cap), now
        self.day, self.n = self._today(), 0
        try:
            d = json.load(open(path)) if path else {}
            if d.get("day") == self.day: self.n = int(d.get("n", 0))
        except (OSError, ValueError): pass

    def _today(self): return time.strftime("%Y-%m-%d", time.localtime(self.now()))

    def allow(self):
        if self._today() != self.day: self.day, self.n = self._today(), 0
        return self.n < self.cap

    def spend(self):
        self.n += 1
        if self.path:
            try:
                tmp = self.path + ".tmp"
                with open(tmp, "w") as f: json.dump({"day": self.day, "n": self.n}, f)
                os.replace(tmp, self.path)
            except OSError: pass


class Buses:
    def __init__(self, url, stops, auth_headers, requestor="clock", rows=MAX_ROWS, fetch=http_post_xml, ttl=180, daily_cap=25,
                 state_path=None, log=lambda *a: None, now=time.time, query="", fmt="siri", quiet_ttl=10800):
        self.base_url, self.query = url, str(query or "").strip().lstrip("?&")
        self.url = self._join(url, self.query)
        self.fmt = "json" if fmt == "json" else "siri"
        self.supports_schedule = self.fmt == "json"          # the timetable-only view (outside the active hours) needs the JSON API
        self.quiet_ttl = quiet_ttl
        self.stops, self.headers, self.requestor = list(stops), dict(auth_headers), requestor
        self.rows, self.fetch, self.ttl, self.log, self.now = max(1, min(MAX_ROWS, int(rows))), fetch, max(30, ttl) if fetch is http_post_xml else ttl, log, now
        self.budget = Budget(state_path, daily_cap, now)
        self.lock = threading.Lock()
        self.cache = {}                  # atco -> {"at": t, "name": str, "svc": [...], "fail_until": t, "error": str}

    @staticmethod
    def _join(url, q): return url + (("&" if "?" in url else "?") + q if q else "")

    def _query_for(self, quiet):
        """The query string; for the timetable-only view real-time is switched off and the look-ahead widened to 10 hours, so a night-time
        look still shows the first buses of the morning."""
        if not quiet: return self.query
        q = re.sub(r"(^|&)live=[^&]*", "", self.query).lstrip("&")
        q += ("&" if q else "") + "live=false"
        if "to_offset=" not in q: q += "&to_offset=PT10:00:00"
        return q

    def call(self, atco, t, quiet=False):
        """(url, body) for one stop: a GET with the stop in the address (json), or the SIRI request (siri)."""
        if self.fmt == "json": return self._join(self.base_url, self._query_for(quiet)).replace("{atco}", atco), None
        return self.url, build_request(atco, self.requestor, t, self.rows + 3)

    def parse(self, raw, t, quiet=False):
        return parse_json(raw, t, sched=quiet) if self.fmt == "json" else parse_visits(raw, t)

    def _ttl_for(self, c, t, quiet=False):
        """Seconds an answer stays fresh: the normal ttl, or longer while the next bus is more than 20 minutes away (35% of the wait, up to 15 minutes),
        because nothing worth a request changes then; this stretches a small daily allowance."""
        if quiet: return self.quiet_ttl                  # the timetable barely changes: a few hours
        soon = min((x["_w"] for x in (c["svc"] or []) if x["_w"] >= t - 60), default=None)
        if soon is None or soon - t < 1200: return self.ttl
        return min(900.0, max(self.ttl, 0.35 * (soon - t)))

    def _refresh(self, atco, t, quiet=False):
        c = self.cache.setdefault((atco, quiet), {"at": 0.0, "name": "", "svc": None, "fail_until": 0.0, "error": ""})
        if c["svc"] is not None and t - c["at"] < self._ttl_for(c, t, quiet): return c
        if t < c["fail_until"]: return c
        if not self.budget.allow():
            if c["error"] != "daily limit reached": self.log("buses: daily request cap reached")
            c["error"] = "daily limit reached"; return c
        try:
            self.budget.spend()
            url, req = self.call(atco, t, quiet)
            name, svc = self.parse(self.fetch(url, req, self.headers), t, quiet)
            c.update(at=t, name=name or c["name"], svc=svc, error="")
        except urllib.error.HTTPError as e:
            c["fail_until"] = t + BACKOFF_S; c["error"] = "rate limited" if e.code == 429 else "bus times refused (HTTP %d)" % e.code
            self.log("buses: HTTP %d" % e.code)
        except Exception as e:
            c["fail_until"] = t + BACKOFF_S; c["error"] = "bus times not reachable" if not isinstance(e, ValueError) else "bus times not understood"
            self.log("buses: %s" % type(e).__name__)             # never the message: it could contain the URL
        return c

    def snapshot(self, quiet=False):
        """quiet=True: the timetable-only view for outside the active hours (JSON format only)."""
        if quiet and not self.supports_schedule: raise RuntimeError("no timetable view for this format")
        with self.lock:
            t = self.now()
            stops, errors, newest = [], [], 0.0
            for label, atco in self.stops:
                c = self._refresh(atco, t, quiet)
                if c["svc"] is None:
                    errors.append(c["error"] or "no bus times yet"); continue
                if c["error"]: errors.append(c["error"])
                newest = max(newest, c["at"])
                left = [s for s in c["svc"] if s["_w"] >= t - 60]                         # a bus that has gone is not shown, however old the answer
                stops.append({"name": label or c["name"] or atco, "svc": [{k: v for k, v in s.items() if k != "_w"} for s in left[:self.rows]]})
            if not stops: raise RuntimeError(errors[0] if errors else "no bus times yet")
            out = {"stops": stops, "t": int(newest), "since": round(max(0.0, t - newest), 1)}
            if errors: out["error"] = errors[0]; out["stale"] = True
            return out


def from_env(env, log=lambda *a: None):
    """A Buses from BUSES_* variables, or None. Unset is silent; set but unusable says why in the log (never the credentials or the URL)."""
    url, stops_raw = str(env.get("BUSES_URL", "")).strip(), str(env.get("BUSES_STOPS", "")).strip()
    if not (url or stops_raw): return None
    problems, stops = [], []
    fmt = str(env.get("BUSES_FORMAT", "") or "siri").strip().lower()
    if fmt not in ("siri", "json"): problems.append("BUSES_FORMAT must be siri or json")
    if not url.startswith("https://"): problems.append("BUSES_URL must be an https:// address")
    elif fmt == "json" and "{atco}" not in url: problems.append("BUSES_URL must contain {atco} for the json format")
    for part in [p.strip() for p in stops_raw.split(",") if p.strip()]:
        label, _, code = part.rpartition("=")
        if not _ATCO.match(code.strip()): problems.append("%r is not an ATCO stop code" % code.strip()[:16]); continue
        stops.append((label.strip()[:30], code.strip()))
    if not stops and not problems: problems.append("BUSES_STOPS is empty")
    if len(stops) > MAX_STOPS: problems.append("at most %d stops" % MAX_STOPS)
    user, pw, key = str(env.get("BUSES_USER", "")), str(env.get("BUSES_PASS", "")), str(env.get("BUSES_APIKEY", "")).strip()
    app_id, app_key = str(env.get("BUSES_APP_ID", "")).strip(), str(env.get("BUSES_APP_KEY", "")).strip()
    headers = {}
    if app_id and app_key: headers["X-App-Id"] = app_id; headers["X-App-Key"] = app_key
    elif user and pw: headers["Authorization"] = "Basic " + base64.b64encode(("%s:%s" % (user, pw)).encode("utf-8")).decode("ascii")
    elif len(key) >= 8: headers[str(env.get("BUSES_APIKEY_HEADER", "") or "x-apikey").strip()] = key
    elif "app_key=" in str(env.get("BUSES_QUERY", "")): pass                       # credentials travel in the query string instead
    else: problems.append("set BUSES_APP_ID and BUSES_APP_KEY (or BUSES_USER and BUSES_PASS, or BUSES_APIKEY, or app_id/app_key in BUSES_QUERY)")
    if problems:
        log("buses OFF: " + "; ".join(problems)); return None
    return Buses(url, stops[:MAX_STOPS], headers, requestor=str(env.get("BUSES_REQUESTOR", "") or user or "clock"),
                 ttl=int(env.get("BUSES_TTL", "") or 180), daily_cap=int(env.get("BUSES_DAILY_CAP", "") or 25), query=str(env.get("BUSES_QUERY", "")), fmt=fmt,
                 state_path=os.path.expanduser(env.get("BUSES_STATE") or "~/work/clock-voice/buses-hits.json"), log=log)
