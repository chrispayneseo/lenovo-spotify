#!/usr/bin/env python3
"""Checks for tools/voice/trains.py and the /trains endpoint, with fake replies (no network, no key).
   python3 tools/voice/test_trains.py
The reply shapes are what the Rail Data Marketplace Live Departure Board is expected to send (LDBWS JSON), from public descriptions: NOT yet
compared with a live reply. After setting it up on the Dell, `curl .../trains` should look like the output of normalise() here."""
import json, os, sys, threading, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trains as T
import clock_voice_service as svc

ok = 0
def check(name, cond):
    global ok
    assert cond, name
    ok += 1
    print("ok   " + name)

KEY = "k3y-SECRET-0123456789"
def dest(name, crs, via=None):
    d = {"locationName": name, "crs": crs}
    if via: d["via"] = via
    return [d]
def svc_(std, etd, to, crs, plat="1", op="South Western Railway", **kw):
    d = {"std": std, "etd": etd, "platform": plat, "operator": op, "isCancelled": False, "destination": dest(to, crs), "serviceID": "id" + std.replace(":", ""), "length": 4}
    d.update(kw); return d
BOARD = {"locationName": "Testton", "crs": "TST", "generatedAt": "2026-11-30T12:00:00+00:00", "nrccMessages": [{"value": "Engineering work <b>this weekend</b>.  See\n website."}],
         "trainServices": [svc_("12:10", "On time", "Southampton Central", "SOU"), svc_("12:25", "12:31", "Salisbury", "SAL", plat=None, op="Great Western Railway"),
                           svc_("12:40", "Cancelled", "Bristol Temple Meads", "BRI", isCancelled=True, cancelReason="a fault with the signalling system"),
                           svc_("12:55", "Delayed", "Southampton Central", "SOU", delayReason="a late running earlier train"),
                           svc_("23:58", "00:03", "Portsmouth Harbour", "PMH", destination=dest("Portsmouth Harbour", "PMH", "via Fareham")), svc_("13:20", "13:20", "Salisbury", "SAL")]}

b = T.normalise(BOARD, 6)
s = {x["std"]: x for x in b["svc"]}
check("station and messages read; markup removed from messages", b["station"] == {"name": "Testton", "crs": "TST"} and b["msg"] == ["Engineering work this weekend. See website."])
check("on time", s["12:10"]["state"] == "ontime" and s["12:10"]["to"] == "Southampton Central" and s["12:10"]["plat"] == "1" and s["12:10"]["len"] == 4)
check("late: minutes late and the new time", s["12:25"]["state"] == "late" and s["12:25"]["late"] == 6 and s["12:25"]["etd"] == "12:31" and s["12:25"]["plat"] == "" and s["12:25"]["op"] == "Great Western Railway")
check("cancelled, with the reason", s["12:40"]["state"] == "cancelled" and s["12:40"]["why"] == "a fault with the signalling system")
check("'Delayed' with no new time is its own state, with the reason", s["12:55"]["state"] == "delayed" and s["12:55"]["why"].startswith("a late running"))
check("a delay across midnight is counted correctly, and a 'via' is kept", s["23:58"]["late"] == 5 and s["23:58"]["to"] == "Portsmouth Harbour via Fareham")
check("an expected time equal to the timetable is on time", s["13:20"]["state"] == "ontime")
check("rows are capped", len(T.normalise(BOARD, 2)["svc"]) == 2)
check("the destination filter keeps only matching services", [x["std"] for x in T.normalise(BOARD, 6, {"SAL"})["svc"]] == ["12:25", "13:20"])
check("a board with nothing due is an empty list, not an error", T.normalise({"GetStationBoardResult": {"locationName": "Testton", "crs": "TST"}})["svc"] == [])
check("the GetStationBoardResult wrapper is read too", len(T.normalise({"GetStationBoardResult": BOARD}, 6)["svc"]) == 6)
for bad in (None, [], {"foo": 1}, "x"):
    try: T.normalise(bad); check("a reply with no board raises (%r)" % (bad,), False)
    except ValueError: check("a reply with no board raises (%r)" % (bad,), True)
check("odd services (no times, strings) do not crash", T.normalise({"locationName": "X", "trainServices": ["x", {}, {"std": "9:5", "etd": "later"}]})["svc"][1]["state"] == "delayed")

calls, state = [], {"now": 1000.0, "mode": "ok"}
def fetch(url, headers):
    calls.append((url, dict(headers)))
    if state["mode"] == "429": raise urllib.error.HTTPError(url, 429, "slow down", {}, None)
    if state["mode"] == "403": raise urllib.error.HTTPError(url, 403, "no", {}, None)
    if state["mode"] == "down": raise OSError("connection refused for " + url)
    return BOARD
logs = []
t = T.Trains("https://api.example/board/{crs}", KEY, "tst", rows=4, fetch=fetch, ttl=10, log=logs.append, now=lambda: state["now"])
snap = t.snapshot()
check("the key goes in the x-apikey header and the code is filled in", calls[0][1] == {"x-apikey": KEY} and calls[0][0] == "https://api.example/board/TST?numRows=4")
check("snapshot: rows, time and age", len(snap["svc"]) == 4 and snap["t"] == 1000 and snap["since"] == 0.0 and "stale" not in snap)
t.snapshot(); check("within the cache time nothing is fetched again", len(calls) == 1)
state["now"] += 11; t.snapshot(); check("after it, one fresh request", len(calls) == 2)
state["now"] += 11; state["mode"] = "429"; snap = t.snapshot()
check("429: the last board is served, marked stale and 'rate limited'", snap["stale"] is True and snap["error"] == "rate limited" and len(snap["svc"]) == 4)
n = len(calls); state["now"] += 20; t.snapshot()
check("after a failure it backs off for 60 s and does not ask again", len(calls) == n)
state["now"] += 41; state["mode"] = "ok"; snap = t.snapshot()
check("then it asks again and recovers", len(calls) == n + 1 and "stale" not in snap)
state["now"] += 11; state["mode"] = "down"; t.snapshot()
check("an unreachable service is logged without its URL or key", logs and all(KEY not in l and "example" not in l for l in logs) and logs[-1].startswith("trains: OSError"))
state["now"] += 100; state["mode"] = "403"; check("a refusal says so", t.snapshot()["error"] == "departures service refused (HTTP 403)")
t2 = T.Trains("https://api.example/b/{crs}?x=1", KEY, "tst", rows=3, query="numRows={rows}&timeWindow=90", to_crs=["SAL"], fetch=fetch, ttl=1, now=lambda: 5000.0)
state["mode"] = "ok"; calls.clear(); t2.snapshot()
check("a filter asks for more rows; extra query text is appended with &", calls[0][0] == "https://api.example/b/TST?x=1&numRows=9&timeWindow=90")
t3 = T.Trains("https://api.example/b/{crs}", KEY, "tst", fetch=lambda u, h: (_ for _ in ()).throw(OSError("x")), now=lambda: 1.0)
try: t3.snapshot(); check("no data at all raises", False)
except RuntimeError: check("no data at all raises", True)

msgs = []
check("from_env: nothing set is silent", T.from_env({}, log=msgs.append) is None and msgs == [])
check("from_env: a bad setup says why, and never prints the key", T.from_env({"TRAINS_URL": "http://x/{crs}", "TRAINS_APIKEY": KEY, "TRAINS_CRS": "RO"}, log=msgs.append) is None
      and "https" in msgs[0] and "three letters" in msgs[0] and KEY not in msgs[0])
check("from_env: the URL must contain {crs}", T.from_env({"TRAINS_URL": "https://x/board", "TRAINS_APIKEY": KEY, "TRAINS_CRS": "ROM"}, log=msgs.append) is None and "{crs}" in msgs[-1])
e = T.from_env({"TRAINS_URL": "https://x/{crs}", "TRAINS_APIKEY": KEY, "TRAINS_CRS": "rom", "TRAINS_ROWS": "99", "TRAINS_TO": "sou, SAL ,xx"})
check("from_env: valid settings (rows capped at 12, filter codes cleaned)", e is not None and e.crs == "ROM" and e.rows == 12 and e.to_crs == {"SOU", "SAL"})

TOK = "t" * 20
def serve(tr):
    srv = svc.make_server(TOK, type("W", (), {"name": "stub"})(), "/nonexistent", "127.0.0.1", 0, log=lambda *a: None, trains=tr)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
def get(srv, path, tok=TOK):
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.server_address[1], path), headers={"X-Token": tok})
    try:
        with urllib.request.urlopen(r) as x: return x.status, json.loads(x.read())
    except urllib.error.HTTPError as err: return err.code, json.loads(err.read())
state["mode"] = "ok"
check("/trains is 404 when not set up (the page hides itself)", get(serve(None), "/trains")[0] == 404)
code, body = get(serve(T.Trains("https://api.example/{crs}", KEY, "TST", fetch=fetch, now=lambda: 9000.0)), "/trains")
check("/trains serves the board and never contains the key", code == 200 and len(body["svc"]) == 6 and KEY not in json.dumps(body))
check("/trains needs the token", get(serve(T.Trains("https://api.example/{crs}", KEY, "TST", fetch=fetch)), "/trains", tok="x" * 20)[0] == 401)
state["mode"] = "down"
code, body = get(serve(T.Trains("https://api.example/{crs}", KEY, "TST", fetch=fetch, now=lambda: 9500.0)), "/trains")
check("/trains is 502 with a plain message when there is nothing to serve", code == 502 and "error" in body and KEY not in json.dumps(body) and "example" not in json.dumps(body))

# ----- one combined answer for the Departures page (trains + buses) -----
class FakeBuses:
    def snapshot(self): return {"stops": [{"name": "Test Stop", "svc": [{"line": "X7", "to": "Southampton", "min": 4, "live": True}]}], "t": 1, "since": 0.0}
class BrokenBuses:
    def snapshot(self): raise RuntimeError("bus times not reachable")
state["mode"] = "ok"
mk = lambda: T.Trains("https://api.example/{crs}", KEY, "TST", fetch=fetch, now=lambda: 9900.0)
def serve2(tr, bu):
    srv = svc.make_server(TOK, type("W", (), {"name": "stub"})(), "/nonexistent", "127.0.0.1", 0, log=lambda *a: None, trains=tr, buses=bu)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
check("/departures is 404 when neither trains nor buses are set up", get(serve2(None, None), "/departures")[0] == 404)
code, body = get(serve2(mk(), FakeBuses()), "/departures")
check("/departures carries both, with a time", code == 200 and len(body["trains"]["svc"]) == 6 and body["buses"]["stops"][0]["svc"][0]["line"] == "X7" and body["t"] > 0)
code, body = get(serve2(mk(), None), "/departures")
check("/departures with only trains has no buses part", code == 200 and "trains" in body and "buses" not in body)
code, body = get(serve2(None, FakeBuses()), "/departures")
check("/departures with only buses has no trains part", code == 200 and "buses" in body and "trains" not in body)
code, body = get(serve2(mk(), BrokenBuses()), "/departures")
check("one source failing leaves the other intact and says why in its own part", code == 200 and len(body["trains"]["svc"]) == 6 and body["buses"] == {"error": "bus times not reachable"})
check("/departures needs the token", get(serve2(mk(), None), "/departures", tok="x" * 20)[0] == 401)
n0 = len(calls); code, body = get(serve2(mk(), FakeBuses()), "/departures?check=1")
check("/departures?check=1 says what exists and asks no provider (no request spent)", code == 200 and body == {"exists": True, "trains": True, "buses": True} and len(calls) == n0)
check("/departures?check=1 is 404 when nothing is set up", get(serve2(None, None), "/departures?check=1")[0] == 404)

# ----- active hours: outside them no provider is asked -----
for txt, want in (("7-20", (420, 1200)), ("07:00-20:00", (420, 1200)), ("6:30-21", (390, 1260)), ("", None), ("always", None), ("0-24", None)):
    check("parse_hours(%r)" % txt, svc.parse_hours(txt) == want)
for bad in ("20-7", "7", "x-y", "7-25", "-5"):
    try: svc.parse_hours(bad); check("parse_hours rejects %r" % bad, False)
    except ValueError: check("parse_hours rejects %r" % bad, True)
os.environ["TZ"] = "UTC"; time.tzset()
at = lambda h, m=0: time.mktime((2026, 11, 30, h, m, 0, 0, 0, 0))
check("in_hours: 06:59 no, 07:00 yes, 19:59 yes, 20:00 no", [svc.in_hours((420, 1200), at(6, 59)), svc.in_hours((420, 1200), at(7)), svc.in_hours((420, 1200), at(19, 59)), svc.in_hours((420, 1200), at(20))] == [False, True, True, False] and svc.in_hours(None, at(3)) is True)
class CountBuses:
    n = 0
    def snapshot(self): CountBuses.n += 1; return {"stops": [], "t": 1, "since": 0.0}
def serve3(hours, when):
    srv = svc.make_server(TOK, type("W", (), {"name": "stub"})(), "/nonexistent", "127.0.0.1", 0, log=lambda *a: None, trains=T.Trains("https://api.example/{crs}", KEY, "TST", fetch=fetch, now=lambda: 9900.0), buses=CountBuses(), hours=hours, clock=lambda: when)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
n0, b0 = len(calls), CountBuses.n
code, body = get(serve3((420, 1200), at(6, 59)), "/departures")
check("outside the hours, trains show the timetable only (no status, platform or reason), marked sched with the active hours", code == 200 and body["trains"]["sched"] is True and body["trains"]["from"] == "07:00" and body["trains"]["until"] == "20:00"
      and all(x["state"] == "sched" and x["plat"] == "" and "why" not in x and "late" not in x for x in body["trains"]["svc"]) and len(body["trains"]["svc"]) == 6)
check("outside the hours a source with no timetable view just says quiet, and is not asked", body["buses"] == {"quiet": True, "from": "07:00", "until": "20:00"} and CountBuses.n == b0)
tq = T.Trains("https://api.example/{crs}", KEY, "TST", fetch=fetch, now=lambda: state["now"])
state["now"] = 20000.0; tq.snapshot(quiet=True); nq = len(calls); state["now"] += 600; tq.snapshot(quiet=True)
check("the trains timetable view is refreshed at most every 30 minutes", len(calls) == nq)
state["now"] += 1300; tq.snapshot(quiet=True)
check("and after 30 minutes it is asked again", len(calls) == nq + 1)
code, body = get(serve3((420, 1200), at(7)), "/departures")
check("inside the hours the providers are asked as usual", code == 200 and len(body["trains"]["svc"]) == 6 and "stops" in body["buses"] and CountBuses.n == b0 + 1)
code, body = get(serve3((420, 1200), at(3)), "/departures?check=1")
check("the existence check works at any hour", code == 200 and body["exists"] is True)
print("%d checks passed" % ok)
