#!/usr/bin/env python3
"""Checks for tools/voice/flights.py and its /flights endpoint, with a fake fetch (no network).
   python3 tools/voice/test_flights.py
The payload shapes below are what airplanes.live and adsbdb are expected to return (written from their public descriptions, NOT yet
checked against the live services): run the service on the Dell once and compare `curl .../flights` with these fixtures."""
import json, os, sys, threading, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flights as F
import clock_voice_service as svc

ok = 0
def check(name, cond):
    global ok
    assert cond, name
    ok += 1
    print("ok   " + name)

LAT, LON = 10.0, 10.0            # arbitrary test centre
def at(dn_nm, de_nm):            # lat/lon offset north/east of the centre in nautical miles
    import math
    return LAT + dn_nm / 60.0, LON + de_nm / (60.0 * math.cos(math.radians(LAT)))

def ac(hexid, flight, dn, de, **kw):
    la, lo = at(dn, de)
    d = {"hex": hexid, "flight": flight, "lat": la, "lon": lo, "alt_baro": 3500, "gs": 180.4, "track": 90.0, "baro_rate": -700, "t": "A320", "r": "G-TEST", "seen_pos": 1.2}
    d.update(kw); return d

SKY = {"ac": [ac("400ABC", "BAW123  ", 3, 4), ac("4CA111", "RYR9XY  ", 10, 0, alt_baro="ground", gs=12),
              ac("AAAAAA", "", 40, 0),                                   # outside 25 nm
              {"hex": "BBBBBB", "flight": "NOPOS"},                       # no position
              ac("400DEF", "G-ABCD", 1, 1, t="C172", r=None)]}

calls = []
state = {"fail": False, "now": 1000.0}
def fetch(url, timeout=8):
    calls.append(url)
    if state["fail"] and "point" in url: raise OSError("down")
    if "/point/" in url: return SKY
    if "/aircraft/400abc" in url.lower(): return {"response": {"aircraft": {"manufacturer": "Airbus", "type": "A320 232", "registered_owner": "British Airways", "registration": "G-EUUU"}}}
    if "/callsign/BAW123" in url: return {"response": {"flightroute": {"callsign": "BAW123", "airline": {"name": "British Airways"},
        "origin": {"iata_code": "EDI", "icao_code": "EGPH", "municipality": "Edinburgh", "name": "Edinburgh Airport"},
        "destination": {"iata_code": "LHR", "icao_code": "EGLL", "municipality": "London", "name": "Heathrow"}}}}
    raise urllib.error.HTTPError(url, 404, "unknown", {}, None)

f = F.Flights(LAT, LON, 25, fetch=fetch, ttl=10, now=lambda: state["now"])
s = f.snapshot()
ids = [a["id"] for a in s["ac"]]
check("only aircraft with a position inside the radius", ids == ["400def", "400abc", "4ca111"])
check("sorted nearest first, distance and bearing given", s["ac"][0]["d"] < s["ac"][1]["d"] and 40 <= s["ac"][0]["b"] <= 50 and abs(s["ac"][1]["b"] - 53) <= 2)
a = s["ac"][1]
check("fields normalised (callsign trimmed, speed int, vertical rate, age)", a["cs"] == "BAW123" and a["gs"] == 180 and a["vr"] == -700 and a["age"] == 1.2 and a["trk"] == 90.0)
check("ground traffic flagged with no altitude", s["ac"][2]["gnd"] is True and s["ac"][2]["alt"] is None)
check("centre and radius come back for the map", s["lat"] == 10.0 and s["lon"] == 10.0 and s["nm"] == 25.0 and s["t"] == 1000)
check("first snapshot has no detail yet but queued lookups for flight-like callsigns only",
      "ty" not in a and f.todo.qsize() == 3 + 2)       # 3 hexes + BAW123 and RYR9XY (G-ABCD is a registration, not a flight)
while f.lookup_one(): pass
s = f.snapshot()
a = [x for x in s["ac"] if x["id"] == "400abc"][0]
check("detail merged: type, owner, airline, route", a["ty"] == "Airbus A320 232" and a["op"] == "British Airways" and a["air"] == "British Airways"
      and a["from"]["iata"] == "EDI" and a["to"]["city"] == "London")
check("unknown aircraft and callsigns stay plain (404 remembered)", "from" not in [x for x in s["ac"] if x["id"] == "4ca111"][0])
n = len(calls)
s = f.snapshot()
check("within the cache time nothing is fetched again", len(calls) == n)
state["now"] += 3; check("snapshot says how old its positions are", f.snapshot()["since"] == 3.0); state["now"] -= 3
state["now"] += 11
f.snapshot()
check("after the cache time one fresh position request, no repeated lookups", len(calls) == n + 1 and f.todo.qsize() == 0)
state["now"] += 11; state["fail"] = True
s = f.snapshot()
check("source down: last data served, marked stale", s.get("stale") is True and len(s["ac"]) == 3 and s["error"])
g = F.Flights(LAT, LON, 25, fetch=fetch, now=lambda: 0)
state["fail"] = True
try: g.snapshot(); check("source down with no data raises", False)
except OSError: check("source down with no data raises", True)
state["fail"] = False
check("lookups can be switched off", F.Flights(LAT, LON, 25, fetch=fetch, lookups=False).snapshot() and True)
h = F.Flights(LAT, LON, 25, fetch=fetch, lookups=False); h.snapshot()
check("lookups off: nothing queued", h.todo.qsize() == 0)
check("flight-like callsigns", F.looks_like_flight("BAW123") and F.looks_like_flight("EZY45AB") and not F.looks_like_flight("G-ABCD") and not F.looks_like_flight("N123AB") and not F.looks_like_flight(""))
check("from_env needs a valid centre", F.from_env({}) is None and F.from_env({"FLIGHTS_LAT": "x", "FLIGHTS_LON": "1"}) is None and F.from_env({"FLIGHTS_LAT": "95", "FLIGHTS_LON": "1"}) is None)
msgs = []
check("from_env: unset is silent", F.from_env({}, log=msgs.append) is None and msgs == [])
check("from_env: set but unusable is logged", F.from_env({"FLIGHTS_LAT": "x", "FLIGHTS_LON": "1"}, log=msgs.append) is None and len(msgs) == 1 and "FLIGHTS OFF" in msgs[0].upper() and "decimal degrees" in msgs[0])
q = F.from_env({"FLIGHTS_LAT": " 10.5 ", "FLIGHTS_LON": "-3.25\u00b0"})
check("from_env: forgives a degree sign and spaces", q is not None and q.lat == 10.5 and q.lon == -3.25)
e = F.from_env({"FLIGHTS_LAT": "10", "FLIGHTS_LON": "10", "FLIGHTS_RADIUS_NM": "400", "FLIGHTS_LOOKUPS": "0"})
check("from_env: radius capped at 250, lookups off", e.radius == 250.0 and e.lookups is False)
check("distance and bearing", abs(F.dist_bearing(10, 10, 11, 10)[0] - 60) < 0.01 and abs(F.dist_bearing(10, 10, 10, 10.1)[1] - 90) < 0.5)

# ----- HTTP endpoint -----
TOK = "t" * 20
def serve(fl):
    srv = svc.make_server(TOK, type("W", (), {"name": "stub"})(), "/nonexistent", "127.0.0.1", 0, log=lambda *a: None, flights=fl)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
def get(srv, path, tok=TOK):
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.server_address[1], path), headers={"X-Token": tok})
    try:
        with urllib.request.urlopen(r) as x: return x.status, json.loads(x.read())
    except urllib.error.HTTPError as err: return err.code, json.loads(err.read())
s1 = serve(None)
check("/flights is 404 when not set up (the page hides itself)", get(s1, "/flights")[0] == 404)
s2 = serve(F.Flights(LAT, LON, 25, fetch=fetch, lookups=False))
code, body = get(s2, "/flights")
check("/flights serves the snapshot", code == 200 and len(body["ac"]) == 3)
check("/flights needs the token", get(s2, "/flights", tok="x" * 20)[0] == 401)
state["fail"] = True
s3 = serve(F.Flights(LAT, LON, 25, fetch=fetch, lookups=False))
check("/flights is 502 when the source is down and nothing is cached", get(s3, "/flights")[0] == 502)
print("%d checks passed" % ok)
