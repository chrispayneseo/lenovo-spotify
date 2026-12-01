#!/usr/bin/env python3
"""Checks for tools/voice/basemap.py and the /flights/basemap endpoint, with a synthetic Overpass reply (no network).
   python3 tools/voice/test_basemap.py
The reply shape (`out geom`: ways with a geometry list, nodes with lat/lon and tags) follows Overpass's documented JSON; it has NOT yet
been compared with a live reply: after the first `basemap.py build` on the Dell, `basemap.py stats` should show plausible counts."""
import io, json, math, os, sys, tempfile, threading, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import basemap as B
import flights as F
import clock_voice_service as svc

ok = 0
def check(name, cond):
    global ok
    assert cond, name
    ok += 1
    print("ok   " + name)

def synthetic_osm(lat0, lon0):
    """A made-up region: wavy coast to the south, a motorway, A roads, a grid of B roads, a railway, a runway, towns."""
    k = 60 * math.cos(math.radians(lat0))
    ll = lambda x, y: {"lat": lat0 + y / 60.0, "lon": lon0 + x / k}
    way = lambda i, tags, pts: {"type": "way", "id": i, "tags": tags, "geometry": [ll(x, y) for x, y in pts]}
    els = [
        way(1, {"natural": "coastline"}, [(x / 20.0, -14 + 2.5 * math.sin(x / 100.0) + 0.3 * math.sin(x / 7.0)) for x in range(-1000, 1001)]),
        way(2, {"highway": "motorway"}, [(-40 + t * 0.1, -20 + t * 0.06 + 3 * math.sin(t / 60.0)) for t in range(0, 801)]),
        way(3, {"highway": "primary"}, [(x * 0.5, 8) for x in range(-80, 81)]),
        way(4, {"highway": "secondary"}, [(-6 + y * 0.02, y * 0.5 - 20) for y in range(0, 80)]),
        way(5, {"highway": "tertiary"}, [(3, y * 0.25) for y in range(-20, 20)]),
        way(6, {"highway": "residential"}, [(0, 0), (1, 1)]),                       # not a main road: ignored
        way(7, {"highway": "primary"}, [(x, 80) for x in range(-20, 21)]),          # far outside the radius: dropped
        way(8, {"railway": "rail"}, [(-30 + t * 0.075, 4 * math.sin(t / 90.0) - 5) for t in range(0, 801)]),
        way(9, {"aeroway": "runway"}, [(3.0, -2.0), (4.4, -1.7)]),
        {"type": "node", "id": 20, "lat": ll(-12, 6)["lat"], "lon": ll(-12, 6)["lon"], "tags": {"place": "city", "name": "Testcity"}},
        {"type": "node", "id": 21, "lat": ll(14, 9)["lat"], "lon": ll(14, 9)["lon"], "tags": {"place": "town", "name": "Townsville"}},
        {"type": "node", "id": 22, "lat": ll(2, -5)["lat"], "lon": ll(2, -5)["lon"], "tags": {"place": "village", "name": "Smallham"}},
        {"type": "node", "id": 23, "lat": ll(50, 0)["lat"], "lon": ll(50, 0)["lon"], "tags": {"place": "town", "name": "Faraway"}},
        {"type": "node", "id": 24, "lat": ll(1, 1)["lat"], "lon": ll(1, 1)["lon"], "tags": {"place": "village"}},                  # no name: dropped
    ]
    return {"elements": els}

if __name__ == "__main__":
    LAT, LON = 12.3456, -7.8912          # distinctive and arbitrary: must never appear in the output
    osm = synthetic_osm(LAT, LON)
    m = B.convert(osm, LAT, LON, 25)

    x, y = B.project(LAT, LON, LAT + 1 / 60.0, LON)
    check("projection: one nautical mile north is y = 1, x = 0", abs(y - 1) < 1e-9 and abs(x) < 1e-9)
    x, y = B.project(LAT, LON, LAT, LON + 1 / (60 * math.cos(math.radians(LAT))))
    check("projection: one nautical mile east is x = 1", abs(x - 1) < 1e-9 and abs(y) < 1e-9)

    line = [(i * 0.01, 0.0) for i in range(1000)]
    check("simplify: a straight line collapses to its two ends", B.simplify(line, 0.02) == [line[0], line[-1]])
    wavy = [(i * 0.05, 2 * math.sin(i * 0.02)) for i in range(1200)]
    simp = B.simplify(wavy, 0.02)
    def dist_to_poly(p, poly):
        best = 1e9
        for (ax, ay), (bx, by) in zip(poly, poly[1:]):
            dx, dy = bx - ax, by - ay; L2 = dx * dx + dy * dy
            t = 0 if L2 == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
            best = min(best, math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy))
        return best
    check("simplify: far fewer points, none further than the tolerance from the result", len(simp) < len(wavy) / 8 and max(dist_to_poly(p, simp) for p in wavy) <= 0.0201)

    check("coast, main roads, minor roads, rail and runway are all there", len(m["coast"]) >= 1 and len(m["major"]) >= 2 and len(m["minor"]) >= 2 and len(m["rail"]) >= 1 and len(m["air"]) == 1)
    check("a residential street is ignored and a road 80 nm away is dropped", len(m["major"]) == 2 and all(abs(v) <= 26 * B.Q * 1.1 + 400 for run in m["major"] for v in run[1::2]))
    check("everything stays inside the circle (plus one point of overshoot)", all(math.hypot(r[i], r[i + 1]) / B.Q <= 25 * 1.04 + 3.5 for kind in ("coast", "major", "minor", "rail") for r in m[kind] for i in range(0, len(r), 2)))
    check("simplified: the 2001-point coast is a small fraction of its size", sum(len(r) // 2 for r in m["coast"]) < 400)
    names = [p["n"] for p in m["places"]]
    check("places: far and unnamed ones dropped, city first", names == ["Testcity", "Townsville", "Smallham"] and [p["k"] for p in m["places"]] == [0, 1, 2])
    text = json.dumps(m, separators=(",", ":"))
    check("the output holds no latitude, longitude or the centre's numbers", "lat" not in text and "lon" not in text and "12.3456" not in text and "7.8912" not in text and "123456" not in text)
    check("coordinates are integers (hundredths of a nautical mile)", all(isinstance(v, int) for kind in ("coast", "major", "minor", "rail", "air") for r in m[kind] for v in r))
    check("small enough for the clock", len(text) < 60 * 1024)

    old = B.MAX_BYTES
    B.MAX_BYTES = 1500
    msgs = []
    m2, t2 = B.build(LAT, LON, 25, osm=osm, log=msgs.append)
    B.MAX_BYTES = old
    check("build: too big at the first tolerance, so it simplifies more until it fits", len(t2) <= 1500 and len(t2) < len(text) and any("simplifying more" in s for s in msgs))

    q = B.overpass_query(LAT, LON, 25)
    check("query asks for coast, roads, rail, runways and places within the radius", all(s in q for s in ('"natural"="coastline"', "motorway", '"railway"="rail"', '"aeroway"="runway"', '"place"', "out geom", "around:50930,12.34560,-7.89120")))

    calls = []
    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass
    def opener(req, timeout=0):
        calls.append((req.full_url, req.data, req.headers.get("User-agent")))
        if len(calls) == 1: raise urllib.error.URLError("busy")
        return Resp(json.dumps({"elements": []}).encode())
    got = B.download("QUERY", endpoints=["https://one.example/x", "https://two.example/x"], opener=opener, log=lambda *a: None)
    check("download: a failing server falls back to the next", got == {"elements": []} and len(calls) == 2 and calls[1][0].startswith("https://two"))
    check("download: POSTs the query with a generic user agent", calls[1][1] == b"data=QUERY" and calls[1][2] == B.UA)
    try:
        B.download("Q", endpoints=["https://a.example"], opener=lambda *a, **k: (_ for _ in ()).throw(OSError("down")), log=lambda *a: None); check("download: all servers down raises", False)
    except RuntimeError:
        check("download: all servers down raises", True)

    d = tempfile.mkdtemp(); envf = os.path.join(d, "env")
    open(envf, "w").write("CLOCK_VOICE_TOKEN=secret-secret-1234\nPOCKETCASTS_PASSWORD=hunter2\nFLIGHTS_LAT=12.5°\nFLIGHTS_LON = -7.5\n")
    e = B.read_env_file(envf)
    check("env file: only FLIGHTS_ lines are read, secrets are not", sorted(e) == ["FLIGHTS_LAT", "FLIGHTS_LON"] and "hunter2" not in json.dumps(e))

    path = os.path.join(d, "basemap.json"); open(path, "w").write(text)
    buf = io.StringIO(); so = sys.stdout; sys.stdout = buf
    try: B.main(["basemap.py", "stats", path])
    finally: sys.stdout = so
    check("stats prints the counts", "coast" in buf.getvalue() and "places 3" in buf.getvalue())

    # ----- two tiers: the main tier fills the screen corners, the detail tier only the zoomed-in views -----
    k0 = 60 * math.cos(math.radians(LAT))
    ll2 = lambda x, y: {"lat": LAT + y / 60.0, "lon": LON + x / k0}
    way2 = lambda tags, pts: {"type": "way", "id": 1, "tags": tags, "geometry": [ll2(x, y) for x, y in pts]}
    tier = B.convert({"elements": [
        way2({"highway": "primary"}, [(x, 40) for x in range(-5, 6)]),                        # 40 nm out: kept (main tier reaches 46)
        way2({"highway": "tertiary"}, [(x, 35) for x in range(-5, 6)]),                       # 35 nm out: dropped (detail tier reaches 24)
        way2({"highway": "tertiary"}, [(x, 10) for x in range(-5, 6)]),                       # 10 nm out: kept
        {"type": "node", "id": 2, "lat": ll2(0, 40)["lat"], "lon": ll2(0, 40)["lon"], "tags": {"place": "town", "name": "FarTown"}},
        {"type": "node", "id": 3, "lat": ll2(0, 30)["lat"], "lon": ll2(0, 30)["lon"], "tags": {"place": "village", "name": "FarVillage"}},
        {"type": "node", "id": 4, "lat": ll2(0, 10)["lat"], "lon": ll2(0, 10)["lon"], "tags": {"place": "village", "name": "NearVillage"}},
    ]}, LAT, LON, 46)
    check("tiers: a main road 40 nm out is kept, a B road 35 nm out is not, one 10 nm out is", len(tier["major"]) == 1 and len(tier["minor"]) == 1 and tier["minor"][0][1] == 1000)
    check("tiers: a town 40 nm out is kept, a village 30 nm out is not, a near village is", sorted(p["n"] for p in tier["places"]) == ["FarTown", "NearVillage"] and tier["d"] == 24.0 and tier["r"] == 46.0)
    near = [(i * 0.1, 3 + 0.2 * math.sin(i * 0.5)) for i in range(200)]
    far = [(i * 0.1, 30 + 0.2 * math.sin(i * 0.5)) for i in range(200)]
    nm = B.convert({"elements": [way2({"natural": "coastline"}, near)]}, LAT, LON, 46)
    fm = B.convert({"elements": [way2({"natural": "coastline"}, far)]}, LAT, LON, 46)
    check("simplification is coarser far from the clock than near it", len(fm["coast"][0]) < len(nm["coast"][0]) and B.run_tolerance(far, 0.02) == 0.08 and B.run_tolerance(near, 0.02) == 0.02)
    q2 = B.overpass_query(LAT, LON, 46, 24)
    check("query: main tier around 46 nm, detail tier (B roads, villages) around 24 nm", "around:93711" in q2 and q2.count("around:48892") == 2 and q2.count("around:93711") == 5)

    # ----- HTTP endpoint -----
    TOK = "t" * 20
    def serve(fl):
        srv = svc.make_server(TOK, type("W", (), {"name": "stub"})(), "/nonexistent", "127.0.0.1", 0, log=lambda *a: None, flights=fl)
        threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
    def get(srv, p, tok=TOK):
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.server_address[1], p), headers={"X-Token": tok})
        try:
            with urllib.request.urlopen(r) as x: return x.status, x.read()
        except urllib.error.HTTPError as err: return err.code, err.read()
    nofile = serve(F.Flights(10, 10, lookups=False, basemap_path=os.path.join(d, "missing.json")))
    check("/flights/basemap is 404 until it has been built", get(nofile, "/flights/basemap")[0] == 404)
    s2 = serve(F.Flights(10, 10, lookups=False, basemap_path=path))
    code, body = get(s2, "/flights/basemap")
    check("/flights/basemap serves the file as it is", code == 200 and body == text.encode())
    check("/flights/basemap needs the token", get(s2, "/flights/basemap", tok="x" * 20)[0] == 401)
    check("/flights/basemap is 404 when flights are not set up", get(serve(None), "/flights/basemap")[0] == 404)
    check("from_env points at the default basemap path", F.from_env({"FLIGHTS_LAT": "10", "FLIGHTS_LON": "10"}).basemap_path.endswith("work/clock-voice/basemap.json"))
    print("%d checks passed" % ok)
