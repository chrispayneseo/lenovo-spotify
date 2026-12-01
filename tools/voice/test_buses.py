#!/usr/bin/env python3
"""Checks for tools/voice/buses.py and the /buses endpoint, with a mock SIRI Stop Monitoring reply (no network, no login).
   python3 tools/voice/test_buses.py
The reply follows the SIRI standard's StopMonitoringDelivery / MonitoredStopVisit / MonitoredVehicleJourney / MonitoredCall layout; it has NOT
yet been compared with the live service. After setting it up on the Dell, `curl .../buses` should look like what parse_visits() gives here."""
import base64, json, os, sys, tempfile, threading, time, urllib.error, urllib.request
os.environ["TZ"] = "UTC"; time.tzset()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buses as B
import clock_voice_service as svc

ok = 0
def check(name, cond):
    global ok
    assert cond, name
    ok += 1
    print("ok   " + name)

NOW = 1796040000.0                                 # 2026-11-30 12:00:00 UTC
iso = lambda dt: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW + dt))
def visit(line, dest, aimed, expd=None, monitored=True, cancelled=False, stop="Test Bus Station"):
    return ("<MonitoredStopVisit><RecordedAtTime>%s</RecordedAtTime><MonitoringRef>1900HA100230</MonitoringRef><MonitoredVehicleJourney>"
            "<LineRef>%s</LineRef><DirectionRef>outbound</DirectionRef><PublishedLineName>%s</PublishedLineName><OperatorRef>BLUS</OperatorRef>"
            "<DestinationName>%s</DestinationName><Monitored>%s</Monitored><MonitoredCall><StopPointName>%s</StopPointName>"
            "<AimedDepartureTime>%s</AimedDepartureTime>%s</MonitoredCall></MonitoredVehicleJourney>%s</MonitoredStopVisit>") % (
        iso(0), line, line, dest, "true" if monitored else "false", stop, iso(aimed), ("<ExpectedDepartureTime>%s</ExpectedDepartureTime>" % iso(expd)) if expd is not None else "",
        "<Cancellation>true</Cancellation>" if cancelled else "")
def reply(*visits, ns=True):
    return ('<?xml version="1.0" encoding="UTF-8"?><Siri%s version="1.0"><ServiceDelivery><ResponseTimestamp>%s</ResponseTimestamp>'
            "<StopMonitoringDelivery version=\"1.0\"><ResponseTimestamp>%s</ResponseTimestamp>%s</StopMonitoringDelivery></ServiceDelivery></Siri>") % (
        ' xmlns="http://www.siri.org.uk/siri"' if ns else "", iso(0), iso(0), "".join(visits))

XML = reply(visit("X7", "Southampton General", 300, 300), visit("36", "Winchester", 600, 840), visit("66", "Salisbury", 1800, None, monitored=False),
            visit("2", "Chandlers Ford", 900, None, cancelled=True), visit("4", "Gone", -600, -600), visit("5", "Odd", 3000, 3000, stop="  Stop\n  Name "))
name, sv = B.parse_visits(XML.encode(), NOW)
by = {s["line"]: s for s in sv}
check("the stop's name is read from the reply", name == "Test Bus Station")
check("a bus that has already gone is dropped; the rest are in time order", [s["line"] for s in sv] == ["X7", "36", "2", "66", "5"])
check("live on time: minutes and clock time", by["X7"]["live"] is True and by["X7"]["min"] == 5 and by["X7"]["at"] == "12:05" and by["X7"]["state"] == "ontime" and by["X7"]["to"] == "Southampton General")
check("live and late: minutes late, and the expected time and countdown", by["36"]["state"] == "late" and by["36"]["late"] == 4 and by["36"]["min"] == 14 and by["36"]["at"] == "12:14")
check("not tracked: timetable time, no countdown", by["66"]["live"] is False and by["66"]["min"] is None and by["66"]["at"] == "12:30")
check("cancelled is flagged and never live", by["2"]["state"] == "cancelled" and by["2"]["live"] is False)
check("a reply without the SIRI namespace is read too", len(B.parse_visits(reply(visit("X7", "A", 300, 300), ns=False).encode(), NOW)[1]) == 1)
check("a reply with no buses is an empty list", B.parse_visits(reply().encode(), NOW)[1] == [])
check("zone-less and fractional-second times are accepted", B.parse_time("2026-11-30T12:00:00.123Z") == NOW and B.parse_time("2026-11-30T13:00:00+01:00") == NOW and B.parse_time("nonsense") is None)
for bad, why in ((b"<html><body>Sorry</body></html>", "not a SIRI reply"), (b"nope", "not XML"), (b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><Siri/>', "DTD")):
    try: B.parse_visits(bad, NOW); check("a bad reply is refused (%s)" % why, False)
    except ValueError: check("a bad reply is refused (%s)" % why, True)

req = B.build_request("1900HA100230", "me&you<", NOW)
check("the request names the stop and is well-formed with the requestor escaped", b"<MonitoringRef>1900HA100230</MonitoringRef>" in req.encode() and "me&amp;you&lt;" in req and B.parse_time(req.split("<RequestTimestamp>")[1].split("<")[0]) == NOW)

calls, st = [], {"now": NOW, "mode": "ok"}
def fetch(url, body, headers):
    calls.append((url, body, dict(headers)))
    if st["mode"] == "429": raise urllib.error.HTTPError(url, 429, "slow", {}, None)
    if st["mode"] == "down": raise OSError("refused " + url)
    if st["mode"] == "junk": return b"<html/>"
    return XML.encode()
logs = []
state_file = os.path.join(tempfile.mkdtemp(), "hits.json")
KEY = "k3y-SECRET-0123456789"
b = B.Buses("https://api.example/siri", [("Market", "1900HA100230"), ("", "1900HA100229")], {"x-apikey": KEY}, requestor="clock", rows=3, fetch=fetch, ttl=90,
            daily_cap=6, state_path=state_file, log=logs.append, now=lambda: st["now"])
snap = b.snapshot()
check("two stops, each with its rows, the label used or the stop's own name", [x["name"] for x in snap["stops"]] == ["Market", "Test Bus Station"] and all(len(x["svc"]) == 3 for x in snap["stops"]))
check("each stop is asked for separately, with the login header and the stop in the body", len(calls) == 2 and calls[0][2] == {"x-apikey": KEY} and b"1900HA100230" in calls[0][1].encode() and b"1900HA100229" in calls[1][1].encode())
check("snapshot carries its time and age; no private fields leak", snap["t"] == int(NOW) and snap["since"] == 0.0 and not any("_w" in s for x in snap["stops"] for s in x["svc"]))
b.snapshot(); check("within the cache time nothing is asked again", len(calls) == 2)
st["now"] += 91; b.snapshot(); check("after it, each stop is asked once more", len(calls) == 4)
st["now"] += 91; st["mode"] = "429"; snap = b.snapshot()
check("429: the last answer is served, marked stale, and the service is not asked again for a minute", snap["stale"] is True and snap["error"] == "rate limited" and len(calls) == 6 and (b.snapshot() and len(calls) == 6))
st["now"] += 61; st["mode"] = "ok"
check("the daily cap stops requests: the last answer is served stale", b.budget.n == 6 and b.snapshot().get("error") == "daily limit reached" and len(calls) == 6 and any("daily request cap" in l for l in logs))
check("the counter survives a restart", B.Budget(state_file, 6, lambda: st["now"]).n == 6)
check("a new day resets the budget", B.Budget(state_file, 6, lambda: st["now"] + 86400).allow() is True)
b2 = B.Buses("https://api.example/siri", [("", "1900HA100230")], {}, fetch=fetch, ttl=1, daily_cap=100, state_path=None, log=logs.append, now=lambda: st["now"])
st["mode"] = "down"
try: b2.snapshot(); check("nothing to serve raises", False)
except RuntimeError as e: check("nothing to serve raises a plain message", str(e) == "bus times not reachable")
st["mode"] = "junk"; b3 = B.Buses("https://api.example/siri", [("", "1900HA100230")], {}, fetch=fetch, ttl=1, daily_cap=100, now=lambda: st["now"], log=logs.append)
try: b3.snapshot()
except RuntimeError as e: check("a reply that is not SIRI says so", str(e) == "bus times not understood")
check("failures are logged by type only: no URL, no key", all(KEY not in l and "example" not in l for l in logs))

far = B.Buses("https://api.example/siri", [("", "1900HA100230")], {}, fetch=lambda u, b, h: reply(visit("X7", "Far", 2400, 2400)).encode(), ttl=90, daily_cap=100, now=lambda: st["now"])
st["now"] = NOW; far.snapshot(); fcalls = []
far.fetch = lambda u, b, h: (fcalls.append(1), reply(visit("X7", "Far", 2400, 2400)).encode())[1]
st["now"] = NOW + 91; far.snapshot(); a1 = len(fcalls)
st["now"] = NOW + 500; far.snapshot(); a2 = len(fcalls)
st["now"] = NOW + 700; far.snapshot(); a3 = len(fcalls)
check("a bus 40 minutes away is not worth a request every 90 s: the answer stays fresh for about a third of the wait, shrinking as it gets closer", a1 == 0 and a2 == 0 and a3 == 1)
near = B.Buses("https://api.example/siri", [("", "1900HA100230")], {}, fetch=lambda u, b, h: reply(visit("X7", "Near", 600, 600)).encode(), ttl=90, daily_cap=100, now=lambda: st["now"])
st["now"] = NOW; near.snapshot(); ncalls = []
near.fetch = lambda u, b, h: (ncalls.append(1), reply(visit("X7", "Near", 600, 600)).encode())[1]
st["now"] = NOW + 91; near.snapshot()
check("a bus 10 minutes away is refreshed at the normal pace", len(ncalls) == 1)
st["now"] = NOW
msgs = []
check("from_env: nothing set is silent", B.from_env({}, log=msgs.append) is None and msgs == [])
check("from_env: a bad setup says why and never prints credentials", B.from_env({"BUSES_URL": "http://x", "BUSES_STOPS": "bad!, Market=1900HA100230", "BUSES_USER": "u", "BUSES_PASS": "SECRETPW"}, log=msgs.append) is None
      and "https" in msgs[0] and "ATCO" in msgs[0] and "SECRETPW" not in msgs[0])
check("from_env: needs a login or a key", B.from_env({"BUSES_URL": "https://x/y", "BUSES_STOPS": "1900HA100230"}, log=msgs.append) is None and "BUSES_USER" in msgs[-1] and "BUSES_QUERY" in msgs[-1])
e = B.from_env({"BUSES_URL": "https://x/y", "BUSES_STOPS": "Market=1900HA100230, 1900HA100229", "BUSES_USER": "u", "BUSES_PASS": "p", "BUSES_STATE": os.path.join(tempfile.mkdtemp(), "h.json")})
check("from_env: basic login header, labelled and bare stops, requestor defaults to the user, cap 25 (the free plan allows 30)", e is not None and e.stops == [("Market", "1900HA100230"), ("", "1900HA100229")]
      and e.headers["Authorization"] == "Basic " + base64.b64encode(b"u:p").decode() and e.requestor == "u" and e.budget.cap == 25 and e.ttl == 180)
e2 = B.from_env({"BUSES_URL": "https://x/y", "BUSES_STOPS": "1900HA100230", "BUSES_APIKEY": KEY, "BUSES_APIKEY_HEADER": "Authorization-Key", "BUSES_DAILY_CAP": "50"})
check("from_env: a key in a named header, cap from the setting", e2.headers == {"Authorization-Key": KEY} and e2.budget.cap == 50)
eq = B.from_env({"BUSES_URL": "https://x/y?v=1", "BUSES_STOPS": "1900HA100230", "BUSES_QUERY": "app_id=ID123456&app_key=KEY123456"})
check("from_env: credentials in the query string are added to the URL and need no header", eq is not None and eq.headers == {} and eq.url == "https://x/y?v=1&app_id=ID123456&app_key=KEY123456")
qlog = []
bq = B.Buses("https://api.example/siri", [("", "1900HA100230")], {}, fetch=lambda u, b, h: (_ for _ in ()).throw(OSError("refused " + u)), query="app_id=ID&app_key=SECRETKEY", ttl=1, daily_cap=9, log=qlog.append, now=lambda: NOW)
try: bq.snapshot()
except RuntimeError: pass
check("a failure never logs the URL, so credentials in it stay out of the log", qlog and all("SECRETKEY" not in l and "example" not in l for l in qlog))
gone = B.Buses("https://api.example/siri", [("", "1900HA100230")], {}, fetch=fetch, ttl=10, daily_cap=100, now=lambda: st["now"])
st["mode"] = "ok"; st["now"] = NOW; gone.snapshot(); st["now"] = NOW + 400; st["mode"] = "down"; gs = gone.snapshot()
check("an old answer drops the buses that have already left and says it is stale", gs["stale"] is True and [x["line"] for x in gs["stops"][0]["svc"]] == ["36", "2", "66", "5"])
st["now"] = NOW
check("from_env: more than three stops is refused", B.from_env({"BUSES_URL": "https://x/y", "BUSES_STOPS": "1900HA100230,1900HA100229,1900HA100228,1900HA100227", "BUSES_APIKEY": KEY}, log=msgs.append) is None and "at most 3" in msgs[-1])

import buses_probe as P
env_ = {"BUSES_URL": "https://api.example/siri", "BUSES_QUERY": "app_id=IDVALUE99&app_key=KEYVALUE99", "BUSES_PASS": "pw-secret-1"}
sec = P.secrets_of(env_)
shown = P.mask("GET https://api.example/siri?app_id=IDVALUE99&app_key=KEYVALUE99 says pw-secret-1", sec)
check("probe: every secret (URL, key, app id, password) is masked in what it prints", "KEYVALUE99" not in shown and "IDVALUE99" not in shown and "pw-secret-1" not in shown and "api.example" not in shown and "***" in shown)
envf = os.path.join(tempfile.mkdtemp(), "env")
open(envf, "w").write("CLOCK_VOICE_TOKEN=do-not-read-this-1234\nBUSES_URL=https://api.example/siri\nBUSES_STOPS=1900HA100230\nBUSES_QUERY=app_id=IDVALUE99&app_key=KEYVALUE99\n")
import io, contextlib
buf = io.StringIO()
class Boom(Exception): pass
NOW_SAVED = NOW; NOW = time.time()                      # the probe reads the reply against the real clock: build one for now
XML_LIVE = reply(visit("X7", "Southampton General", 300, 300), visit("36", "Winchester", 600, 840)).encode()
NOW = NOW_SAVED
with contextlib.redirect_stdout(buf): code = P.main(["buses_probe.py", "--env", envf], fetch=lambda url, body, headers: XML_LIVE)
out = buf.getvalue()
buf2 = io.StringIO()
def refuse(url, body, headers): raise urllib.error.HTTPError(url, 401, "Unauthorized for " + url + " key KEYVALUE99", {}, io.BytesIO(b"bad key KEYVALUE99 at https://api.example/siri"))
with contextlib.redirect_stdout(buf2): code2 = P.main(["buses_probe.py", "--env", envf], fetch=refuse)
check("probe: a refusal shows the status and the start of the reply with every secret masked", code2 == 2 and "HTTP 401" in buf2.getvalue() and "KEYVALUE99" not in buf2.getvalue() and "api.example" not in buf2.getvalue() and "***" in buf2.getvalue())
buf3 = io.StringIO()
with contextlib.redirect_stdout(buf3): code3 = P.main(["buses_probe.py", "--env", envf], fetch=lambda u, b, h: b"<html>login KEYVALUE99 page</html>")
check("probe: a reply that is not SIRI shows how it starts, masked", code3 == 3 and "could not read it as SIRI" in buf3.getvalue() and "KEYVALUE99" not in buf3.getvalue() and "login ***" in buf3.getvalue())
check("probe: with a working reply it prints the services and nothing secret", code == 0 and "understood: stop name" in out and "X7" in out and "KEYVALUE99" not in out and "api.example" not in out and "do-not-read" not in out)

# ----- the json format (TransportAPI's ordinary live-bus API) -----
hm = lambda off: time.strftime("%H:%M", time.gmtime(NOW + off))
def jdep(line, to, aimed, exp=None, source="NextBuses", **kw):
    d = {"mode": "bus", "line": line, "line_name": line, "direction": to, "operator": "BLUS", "date": "2026-11-30", "aimed_departure_time": hm(aimed),
         "expected_departure_time": hm(exp) if exp is not None else None, "best_departure_estimate": hm(exp if exp is not None else aimed), "source": source, "dir": "outbound", "id": "x" + line}
    d.update(kw); return d
JSON_ROUTE = json.dumps({"atcocode": "1900HA100230", "stop_name": "Test  Bus Station", "departures": {
    "X7": [jdep("X7", "Southampton", 300, 300), jdep("X7", "Southampton", -600, -600)],
    "36": [jdep("36", "Winchester", 600, 840)],
    "66": [jdep("66", "Salisbury", 1800, None, source="TNDS timetable")],
    "2": [jdep("2", "Chandlers Ford", 900, 900, status="CANCELLED")]}}).encode()
jn, js = B.parse_json(JSON_ROUTE, NOW)
jb = {x["line"]: x for x in js}
check("json: stop name tidied; departed buses dropped; the rest in time order, whether grouped by route or not", jn == "Test Bus Station" and [x["line"] for x in js] == ["X7", "36", "2", "66"]
      and [x["line"] for x in B.parse_json(json.dumps({"departures": [jdep("A", "x", 120, 120), jdep("B", "y", 60, 60)]}), NOW)[1]] == ["B", "A"])
check("json: live on time, live and late, timetable-only, cancelled", jb["X7"]["live"] and jb["X7"]["min"] == 5 and jb["X7"]["at"] == "12:05" and jb["36"]["state"] == "late" and jb["36"]["late"] == 4 and jb["36"]["min"] == 14
      and jb["66"]["live"] is False and jb["66"]["min"] is None and jb["66"]["at"] == "12:30" and jb["2"]["state"] == "cancelled" and jb["2"]["live"] is False and jb["X7"]["to"] == "Southampton")
nd = B.parse_json(json.dumps({"departures": [{"line_name": "9", "direction": "z", "aimed_departure_time": hm(1800)}]}), NOW)[1]
check("json: a time with no date means today", len(nd) == 1 and nd[0]["at"] == "12:30" and nd[0]["live"] is False)
for bad in (b'{"error": "Invalid app_id"}', b"<html/>", b"[]", b'{"departures": 5}'):
    try: B.parse_json(bad, NOW); check("json: a reply with no departures is refused (%r)" % bad[:20], False)
    except ValueError: check("json: a reply with no departures is refused (%r)" % bad[:20], True)
jcalls = []
def jfetch(url, body, headers): jcalls.append((url, body, dict(headers))); return JSON_ROUTE
jb2 = B.Buses("https://api.example/v3/bus/stop/{atco}/live.json", [("Market", "1900HA100230"), ("", "1900HA100229")], {}, fetch=jfetch, query="app_id=ID123456&app_key=KEY123456&group=no&nextbuses=yes",
              ttl=1, daily_cap=100, now=lambda: NOW, fmt="json")
js2 = jb2.snapshot()
check("json: one GET per stop with the stop in the address, the query added, and no body", [c[0] for c in jcalls] == ["https://api.example/v3/bus/stop/1900HA100230/live.json?app_id=ID123456&app_key=KEY123456&group=no&nextbuses=yes",
      "https://api.example/v3/bus/stop/1900HA100229/live.json?app_id=ID123456&app_key=KEY123456&group=no&nextbuses=yes"] and all(c[1] is None for c in jcalls))
check("json: the page gets the same shape as for siri", [x["name"] for x in js2["stops"]] == ["Market", "Test Bus Station"] and js2["stops"][0]["svc"][0]["line"] == "X7" and "_w" not in js2["stops"][0]["svc"][0])
check("from_env: json needs {atco} in the address, and the format must be known", B.from_env({"BUSES_URL": "https://x/y", "BUSES_STOPS": "1900HA100230", "BUSES_QUERY": "app_id=ID123456&app_key=KEY123456", "BUSES_FORMAT": "json"}, log=msgs.append) is None and "{atco}" in msgs[-1]
      and B.from_env({"BUSES_URL": "https://x/{atco}", "BUSES_STOPS": "1900HA100230", "BUSES_QUERY": "app_id=ID123456&app_key=KEY123456", "BUSES_FORMAT": "xml"}, log=msgs.append) is None and "siri or json" in msgs[-1])
ej = B.from_env({"BUSES_URL": "https://x/{atco}/live.json", "BUSES_STOPS": "1900HA100230", "BUSES_QUERY": "app_id=ID123456&app_key=KEY123456", "BUSES_FORMAT": "JSON"})
check("from_env: a valid json setup", ej is not None and ej.fmt == "json" and ej.call("1900HA100230", NOW)[0].startswith("https://x/1900HA100230/live.json?app_id="))
import http.server
seen = []
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _do(self):
        n = int(self.headers.get("Content-Length", "0") or 0); body = self.rfile.read(n) if n else b""
        seen.append((self.command, self.headers.get("x-apikey"), self.headers.get("Content-Type"), body)); self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
    do_GET = do_POST = _do
hs = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=hs.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d/x" % hs.server_address[1]
B.http_post_xml(base, None, {"x-apikey": "k1"}); B.http_post_xml(base, "<a/>", {"x-apikey": "k2"})
check("http: no body is a GET without a content type; a body is a POST as XML", seen[0][0] == "GET" and seen[0][1] == "k1" and seen[0][2] is None and seen[1][0] == "POST" and seen[1][2].startswith("text/xml") and seen[1][3] == b"<a/>")

# ----- shapes taken from TransportAPI's own documentation -----
def tapi_siri(*visits):
    return ('<Siri xmlns="http://www.siri.org.uk/" version="1.0"><ServiceDelivery><ResponseTimestamp>%s</ResponseTimestamp><StopMonitoringDelivery version="1.0">'
            "<ResponseTimestamp>%s</ResponseTimestamp>%s</StopMonitoringDelivery></ServiceDelivery></Siri>") % (iso(0), iso(0), "".join(visits))
def tapi_visit(line, direction, aimed, expd):
    return ("<MonitoredStopVisit><RecordedAtTime>%s</RecordedAtTime><MonitoringRef>1900HA100230</MonitoringRef><MonitoredVehicleJourney>"
            "<FramedVehicleJourneyRef><DataFrameRef>-</DataFrameRef><DatedVehicleJourneyRef>-</DatedVehicleJourneyRef></FramedVehicleJourneyRef><VehicleMode>bus</VehicleMode>"
            "<PublishedLineName>%s</PublishedLineName><DirectionName>%s</DirectionName><OperatorRef>BLUS</OperatorRef><MonitoredCall>"
            "<AimedDepartureTime>%s</AimedDepartureTime><ExpectedDepartureTime>%s</ExpectedDepartureTime></MonitoredCall></MonitoredVehicleJourney></MonitoredStopVisit>") % (iso(0), line, direction, iso(aimed), iso(expd))
tn, ts_ = B.parse_visits(tapi_siri(tapi_visit("A4", "Cippenham, Moreton", 300, 300), tapi_visit("X7", "Southampton", 600, 780)).encode(), NOW)
tb = {x["line"]: x for x in ts_}
check("TransportAPI SIRI: DirectionName is the destination; no stop name in the reply is fine", tb["A4"]["to"] == "Cippenham, Moreton" and tn == "")
check("TransportAPI SIRI (no Monitored flag): expected = aimed is shown as a timetable time, a differing expected time is live and late", tb["A4"]["live"] is False and tb["A4"]["at"] == "12:05"
      and tb["X7"]["live"] is True and tb["X7"]["state"] == "late" and tb["X7"]["late"] == 3 and tb["X7"]["min"] == 13)
rq = B.build_request("1900HA100230", "clock", NOW, visits=8, preview="PT3H")
check("the SIRI request uses TransportAPI's namespace and asks for a limited number of visits over a preview window", 'xmlns="http://www.siri.org.uk/"' in rq and "<MaximumStopVisits>8</MaximumStopVisits>" in rq and "<PreviewInterval>PT3H</PreviewInterval>" in rq and rq.count("<MonitoringRef>") == 1)
def tapi_item(line, direction, aimed, expd, source, cancelled=False):
    hx = (lambda off: hm(off)) if expd is not None else (lambda off: None)
    return {"id": "https://example/x", "mode": "bus", "dir": "outbound", "line": line, "line_name": line, "direction": direction, "operator": "BLUS", "operator_name": "Bluestar",
            "date": "2026-11-30", "aimed_departure_time": hm(aimed), "aimed": {"arrival": {"date": "2026-11-30", "time": hm(aimed)}, "departure": {"date": "2026-11-30", "time": hm(aimed)}},
            "expected_departure_date": "2026-11-30" if expd is not None else None, "expected_departure_time": hx(expd), "expected": {"departure": {"date": "2026-11-30" if expd is not None else None, "time": hx(expd)}},
            "best_departure_estimate": hm(aimed), "status": {"cancellation": {"value": cancelled, "reason": "Vehicle malfunction" if cancelled else None}, "occupancy": {"types": []}}, "source": source}
STOPTT = json.dumps({"request_time": "2026-11-30T12:00:00+00:00", "atcocode": "1900HA100230", "smscode": "hamapmjw", "name": "Romsey Bus Station (Stop A)", "stop_name": "Romsey Bus Station",
    "departures": {"all": [tapi_item("X7", "Southampton", 300, 300, "tnds, Countdown instant"), tapi_item("36", "Winchester", 600, 840, "tnds, Countdown instant"),
                           tapi_item("66", "Salisbury", 1800, None, "tnds"), tapi_item("2", "Chandlers Ford", 900, 900, "tnds, Countdown instant", cancelled=True),
                           tapi_item("4", "Gone", -600, -600, "tnds")]}}).encode()
sn, ss = B.parse_json(STOPTT, NOW)
sb = {x["line"]: x for x in ss}
check("TransportAPI stop_timetables: the stop's own name, the list under departures.all, departed buses dropped", sn == "Romsey Bus Station" and [x["line"] for x in ss] == ["X7", "36", "2", "66"])
check("TransportAPI stop_timetables: a bus with an expected time is live, one without is timetable only", sb["X7"]["live"] is True and sb["X7"]["min"] == 5 and sb["36"]["state"] == "late" and sb["36"]["late"] == 4 and sb["66"]["live"] is False and sb["66"]["at"] == "12:30")
check("TransportAPI stop_timetables: status.cancellation.value decides cancelled, and a False does not cancel the rest", sb["2"]["state"] == "cancelled" and sb["2"]["live"] is False and sb["X7"]["state"] == "ontime" and sb["66"]["state"] == "ontime")
ni = tapi_item("9", "Nested only", 600, 600, "tnds, Countdown instant")
for k in ("aimed_departure_time", "expected_departure_time", "date", "expected_departure_date", "best_departure_estimate"): ni.pop(k)
check("TransportAPI stop_timetables: times are read from the nested aimed/expected blocks too", B.parse_json(json.dumps({"departures": {"all": [ni]}}), NOW)[1][0]["at"] == "12:10")
ha = B.from_env({"BUSES_URL": "https://transportapi.com/v3/uk/bus/stop_timetables/{atco}.json", "BUSES_FORMAT": "json", "BUSES_STOPS": "Market=1900HA100230,1900HA100229",
                 "BUSES_APP_ID": "APPID1234", "BUSES_APP_KEY": "APPKEY1234", "BUSES_QUERY": "live=true&limit=10"})
REAL = json.dumps({"stop_name": "Chambers Avenue", "departures": {"all": [tapi_item("4", "Southampton", 240, 420, "tnds, Vix"), tapi_item("4", "Southampton", 1800, 1800, "tnds, Vix"),
        tapi_item("5", "Eastleigh", 2400, None, "tnds, Vix"), tapi_item("4", "Southampton", 3000, None, "tnds, Vix")]}}).encode()
rn, rs = B.parse_json(REAL, NOW)
check("real-world shape (source 'tnds, Vix' on every item): live is decided by the expected time, not the source text", [x["live"] for x in rs] == [True, True, False, False]
      and rs[0]["state"] == "late" and rs[0]["late"] == 3 and rs[0]["min"] == 7 and rs[1]["state"] == "ontime" and rs[1]["min"] == 30 and rs[2]["min"] is None and rs[2]["at"] == "12:40")
check("from_env: TransportAPI's id and key go in the X-App-Id and X-App-Key headers, the query holds only options", ha is not None and ha.headers == {"X-App-Id": "APPID1234", "X-App-Key": "APPKEY1234"}
      and ha.call("1900HA100230", NOW)[0] == "https://transportapi.com/v3/uk/bus/stop_timetables/1900HA100230.json?live=true&limit=10" and ha.call("1900HA100230", NOW)[1] is None)
bufd = io.StringIO()
NOW_SAVED = NOW; NOW = time.time()
tmpl = tapi_item("4", "Southampton", 600, 600, "tnds, Countdown instant")
live_now = json.dumps({"stop_name": "X", "departures": {"all": [dict(tmpl, date=time.strftime("%Y-%m-%d"), expected_departure_date=time.strftime("%Y-%m-%d"), aimed_departure_time=time.strftime("%H:%M", time.localtime(NOW + 600)), expected_departure_time=time.strftime("%H:%M", time.localtime(NOW + 600)))]}}).encode()
NOW = NOW_SAVED
envj = os.path.join(tempfile.mkdtemp(), "env")
open(envj, "w").write("BUSES_URL=https://api.example/{atco}.json\nBUSES_FORMAT=json\nBUSES_STOPS=1900HA100230\nBUSES_APP_ID=IDSECRET99\nBUSES_APP_KEY=KEYSECRET99\n")
with contextlib.redirect_stdout(bufd): P.main(["buses_probe.py", "--env", envj, "--detail"], fetch=lambda u, b, h: live_now)
check("probe --detail shows the raw timing fields and the source text, with no secrets", "raw fields of the first 1 departures" in bufd.getvalue() and "source='tnds, Countdown instant'" in bufd.getvalue() and "SECRET" not in bufd.getvalue() and "api.example" not in bufd.getvalue())
check("the probe masks the app id and key too", all(x in P.secrets_of({"BUSES_APP_ID": "APPID1234", "BUSES_APP_KEY": "APPKEY1234", "BUSES_URL": "https://x/y"}) for x in ("APPID1234", "APPKEY1234")))
check("from_env: with no login at all it names the settings to use", B.from_env({"BUSES_URL": "https://x/y", "BUSES_STOPS": "1900HA100230"}, log=msgs.append) is None and "BUSES_APP_ID" in msgs[-1])

# ----- the timetable-only view for outside the active hours -----
qcalls = []
def qfetch(url, body, headers): qcalls.append(url); return JSON_ROUTE
bq2 = B.Buses("https://api.example/v3/stop/{atco}.json", [("A", "1900HA100230")], {}, fetch=qfetch, query="live=true&limit=10", ttl=90, quiet_ttl=10800, daily_cap=100, now=lambda: NOW, fmt="json")
bq2.snapshot()
qs = bq2.snapshot(quiet=True)
check("the timetable view asks with real-time off and a 10 hour look-ahead (live=true replaced, limit kept)", qcalls[0].endswith("?live=true&limit=10") and qcalls[1].endswith("?limit=10&live=false&to_offset=PT10:00:00"))
check("the timetable view never marks a bus live and shows clock times", all(s["live"] is False and s["min"] is None for s in qs["stops"][0]["svc"]) and qs["stops"][0]["svc"][0]["at"] == "12:05")
st["now"] = NOW + 3600
bq3 = B.Buses("https://api.example/v3/stop/{atco}.json", [("A", "1900HA100230")], {}, fetch=qfetch, query="live=true&to_offset=PT03:00:00", ttl=90, quiet_ttl=10800, daily_cap=100, now=lambda: st["now"], fmt="json")
n = len(qcalls); bq3.snapshot(quiet=True); bq3.snapshot(quiet=True)
check("a to_offset the user already set is kept, and the timetable answer stays fresh for hours", qcalls[n].endswith("?to_offset=PT03:00:00&live=false") and len(qcalls) == n + 1)
st["now"] = NOW + 3600 + 10801; bq3.snapshot(quiet=True)
check("after the timetable lifetime it is asked again", len(qcalls) == n + 2)
bq4 = B.Buses("https://api.example/siri", [("A", "1900HA100230")], {}, fetch=qfetch, daily_cap=100, now=lambda: NOW)
try: bq4.snapshot(quiet=True); check("the SIRI format has no timetable view", False)
except RuntimeError: check("the SIRI format has no timetable view", bq4.supports_schedule is False)
bq5 = B.Buses("https://api.example/v3/stop/{atco}.json", [("A", "1900HA100230")], {}, fetch=qfetch, query="live=true", ttl=90, daily_cap=100, now=lambda: NOW, fmt="json")
n = len(qcalls); bq5.snapshot(quiet=True); bq5.snapshot()
check("the live view and the timetable view keep separate answers (switching at 07:00 or 20:00 fetches fresh)", len(qcalls) == n + 2)
st["now"] = NOW
TOK = "t" * 20
def serve(bu, tr=None):
    srv = svc.make_server(TOK, type("W", (), {"name": "stub"})(), "/nonexistent", "127.0.0.1", 0, log=lambda *a: None, buses=bu, trains=tr)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
def get(srv, path, tok=TOK):
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.server_address[1], path), headers={"X-Token": tok})
    try:
        with urllib.request.urlopen(r) as x: return x.status, json.loads(x.read())
    except urllib.error.HTTPError as err: return err.code, json.loads(err.read())
st["mode"] = "ok"; st["now"] = NOW
mk = lambda: B.Buses("https://api.example/siri", [("Market", "1900HA100230")], {"x-apikey": KEY}, fetch=fetch, ttl=1, daily_cap=100, now=lambda: NOW)
check("/buses is 404 when not set up", get(serve(None), "/buses")[0] == 404)
code, body = get(serve(mk()), "/buses")
check("/buses serves the stops and never contains the key", code == 200 and body["stops"][0]["name"] == "Market" and KEY not in json.dumps(body))
code, body = get(serve(mk()), "/departures")
check("/departures carries the buses part", code == 200 and body["buses"]["stops"][0]["svc"][0]["line"] == "X7")
check("/buses needs the token", get(serve(mk()), "/buses", tok="x" * 20)[0] == 401)
st["mode"] = "down"
code, body = get(serve(B.Buses("https://api.example/siri", [("", "1900HA100230")], {}, fetch=fetch, ttl=1, daily_cap=100, now=lambda: NOW)), "/buses")
check("/buses is 502 with a plain message when there is nothing to serve", code == 502 and "example" not in json.dumps(body))
print("%d checks passed" % ok)
