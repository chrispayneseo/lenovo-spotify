#!/usr/bin/env python3
"""Vector basemap for the Flights map page. Standard library only.

Run once on the Dell (needs internet): it asks OpenStreetMap's Overpass service for the coastline, main roads, railways,
runways and town names around the clock, simplifies them and writes ONE compact JSON file that the voice service serves at
GET /flights/basemap. The clock draws it under the range rings (no live map tiles, nothing fetched while you look).

  python3 tools/voice/basemap.py build --env ~/work/clock-voice/env      # download + write (about a minute)
  python3 tools/voice/basemap.py stats [file]                            # sizes and counts of the written file

Settings come from FLIGHTS_LAT, FLIGHTS_LON, FLIGHTS_RADIUS_NM (same as flights.py) read from --env or the environment;
FLIGHTS_BASEMAP overrides the output path (default ~/work/clock-voice/basemap.json).

The output holds positions in hundredths of a nautical mile EAST and NORTH of the clock, never latitude/longitude, so the file
does not reveal where the clock is (the town names do hint at the region; it stays on the Dell and is not committed).
Map data (c) OpenStreetMap contributors, ODbL. One request per build: do not run it in a loop.
"""
import json, math, os, sys, time, urllib.parse, urllib.request

NM_M = 1852.0
NM_PER_DEG = 60.0
ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
UA = "clock-basemap/1"
Q = 100                      # output unit: 1/100 nautical mile
MAJOR = {"motorway", "trunk", "primary"}
MINOR = {"secondary", "tertiary"}
PLACE_RANK = {"city": 0, "town": 1, "village": 2}
MAX_BYTES = 600 * 1024       # raise the simplification until the file fits
MAX_PLACES = 140


def overpass_query(lat, lon, radius_nm):
    r = int(radius_nm * NM_M * 1.1)
    a = "(around:%d,%.5f,%.5f)" % (r, lat, lon)
    return ("[out:json][timeout:120];("
            'way["natural"="coastline"]%s;'
            'way["highway"~"^(motorway|trunk|primary|secondary|tertiary)$"]%s;'
            'way["railway"="rail"]%s;'
            'way["aeroway"="runway"]%s;'
            'node["place"~"^(city|town|village)$"]%s;'
            ");out geom;") % (a, a, a, a, a)


def download(query, endpoints=ENDPOINTS, opener=urllib.request.urlopen, log=print):
    data = urllib.parse.urlencode({"data": query}).encode()
    last = None
    for url in endpoints:
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
            with opener(req, timeout=180) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            last = e
            log("overpass %s: %s" % (url, e))
    raise RuntimeError("no Overpass server answered: %s" % last)


def project(lat0, lon0, lat, lon):
    """(east, north) in nautical miles from the centre (same flat-earth maths as the clock page)."""
    return (lon - lon0) * NM_PER_DEG * math.cos(math.radians(lat0)), (lat - lat0) * NM_PER_DEG


def simplify(pts, tol):
    """Douglas-Peucker without recursion; pts is a list of (x, y)."""
    n = len(pts)
    if n < 3: return list(pts)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]; bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        seg = math.hypot(dx, dy)
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / seg if seg > 1e-12 else math.hypot(px - ax, py - ay)
            if d > best: best, bi = d, i
        if best > tol:
            keep[bi] = True
            stack.append((a, bi)); stack.append((bi, b))
    return [p for p, k in zip(pts, keep) if k]


def clip_runs(pts, radius):
    """Runs of consecutive points inside the circle, each extended by one point either side so lines still reach the edge."""
    inside = [math.hypot(x, y) <= radius for x, y in pts]
    runs, cur = [], []
    for i, p in enumerate(pts):
        if inside[i] or (i > 0 and inside[i - 1]) or (i + 1 < len(pts) and inside[i + 1]):
            cur.append(p)
        else:
            if len(cur) > 1: runs.append(cur)
            cur = []
    if len(cur) > 1: runs.append(cur)
    return runs


def flat(pts):
    out = []
    for x, y in pts:
        out.append(int(round(x * Q))); out.append(int(round(y * Q)))
    return out


def convert(osm, lat0, lon0, radius_nm, tol=0.02, now=time.time):
    """Overpass `out geom` JSON -> the compact basemap object."""
    radius = float(radius_nm) * 1.04
    lists = {"coast": [], "major": [], "minor": [], "rail": [], "air": []}
    places = []
    for el in osm.get("elements", []):
        tags = el.get("tags") or {}
        if el.get("type") == "node" and "place" in tags and tags["place"] in PLACE_RANK and "lat" in el:
            x, y = project(lat0, lon0, el["lat"], el["lon"])
            name = str(tags.get("name") or "").strip()
            if name and math.hypot(x, y) <= float(radius_nm):
                places.append({"n": name[:24], "x": int(round(x * Q)), "y": int(round(y * Q)), "k": PLACE_RANK[tags["place"]]})
            continue
        if el.get("type") != "way" or not el.get("geometry"): continue
        if tags.get("natural") == "coastline": kind = "coast"
        elif tags.get("highway") in MAJOR: kind = "major"
        elif tags.get("highway") in MINOR: kind = "minor"
        elif tags.get("railway") == "rail": kind = "rail"
        elif tags.get("aeroway") == "runway": kind = "air"
        else: continue
        pts = [project(lat0, lon0, g["lat"], g["lon"]) for g in el["geometry"] if "lat" in g and "lon" in g]
        for run in clip_runs(pts, radius):
            run = simplify(run, 0.005 if kind == "air" else tol)
            if len(run) > 1: lists[kind].append(flat(run))
    places.sort(key=lambda p: (p["k"], -len(p["n"])))
    out = {"v": 1, "q": Q, "r": float(radius_nm), "built": int(now()), "places": places[:MAX_PLACES]}
    out.update(lists)
    return out


def build(lat0, lon0, radius_nm, osm=None, log=print):
    """Download (unless `osm` is given), convert, and raise the simplification until the JSON fits MAX_BYTES."""
    if osm is None: osm = download(overpass_query(lat0, lon0, radius_nm), log=log)
    for tol in (0.02, 0.04, 0.08, 0.16):
        m = convert(osm, lat0, lon0, radius_nm, tol)
        text = json.dumps(m, separators=(",", ":"))
        if len(text) <= MAX_BYTES: break
        log("%d KB at tolerance %.2f nm: simplifying more" % (len(text) // 1024, tol))
    return m, text


def read_env_file(path):
    env = {}
    try:
        for line in open(os.path.expanduser(path), encoding="utf-8", errors="replace"):
            line = line.strip()
            if line.startswith("FLIGHTS_") and "=" in line:
                k, v = line.split("=", 1); env[k.strip()] = v.strip()
    except OSError as e:
        sys.exit("cannot read %s: %s" % (path, e))
    return env


def default_path(env):
    return os.path.expanduser(env.get("FLIGHTS_BASEMAP") or "~/work/clock-voice/basemap.json")


def main(argv):
    if len(argv) < 2 or argv[1] not in ("build", "stats"):
        sys.exit(__doc__)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from flights import _coord
    env = dict(os.environ)
    if "--env" in argv: env.update(read_env_file(argv[argv.index("--env") + 1]))
    if argv[1] == "stats":
        path = argv[2] if len(argv) > 2 and not argv[2].startswith("--") else default_path(env)
        m = json.load(open(path))
        print("%s: %d KB, radius %.0f nm, coast %d, major %d, minor %d, rail %d, runways %d, places %d" % (path, os.path.getsize(path) // 1024, m["r"],
              len(m["coast"]), len(m["major"]), len(m["minor"]), len(m["rail"]), len(m["air"]), len(m["places"])))
        return
    lat, lon = _coord(env.get("FLIGHTS_LAT", "")), _coord(env.get("FLIGHTS_LON", ""))
    if lat is None or lon is None: sys.exit("FLIGHTS_LAT and FLIGHTS_LON are not set (use --env ~/work/clock-voice/env)")
    radius = float(env.get("FLIGHTS_RADIUS_NM", "25") or 25)
    m, text = build(lat, lon, radius)
    path = default_path(env)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f: f.write(text)
    os.replace(tmp, path)
    print("wrote %s: %d KB, coast %d, major roads %d, minor roads %d, rail %d, runways %d, places %d" % (path, len(text) // 1024, len(m["coast"]), len(m["major"]),
          len(m["minor"]), len(m["rail"]), len(m["air"]), len(m["places"])))


if __name__ == "__main__":
    main(sys.argv)
