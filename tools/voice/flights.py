"""Live aircraft near the clock, for the Flights map page. Standard library only.

Positions come from a free ADS-B aggregator that answers `GET <base>/point/<lat>/<lon>/<radius_nm>` with {"ac": [...]}
(adsb.lol by default; airplanes.live uses the same shape but returned 403 to the Dell on 2026-11-30). Aircraft type, registration and owner come from adsbdb.com by hex
code, and origin/destination by callsign. Both are free and key-less but unofficial for this use: they can change, rate-limit
or disappear, so every failure degrades to "less detail" or "last data, marked stale", never to an error page.

Only polls while the clock is asking (the cache lives `ttl` seconds), so nothing runs when nobody looks at the page.
The map centre (the clock's position) comes from the environment on the Dell and is never written to the repository.

  FLIGHTS_LAT, FLIGHTS_LON   map centre (decimal degrees)         required; without them /flights answers 404 and the page hides
  FLIGHTS_RADIUS_NM          radius fetched, default 40 (max 250)
  FLIGHTS_SOURCE             base URL, default https://api.adsb.lol/v2
  FLIGHTS_LOOKUPS=0          skip the adsbdb detail lookups
  FLIGHTS_BASEMAP            path of the basemap file made by basemap.py, default ~/work/clock-voice/basemap.json (served at /flights/basemap)
"""
import json, math, os, queue, threading, time, urllib.request, urllib.error

NM_PER_DEG = 60.0
DEFAULT_RADIUS_NM = 40         # the map fills the screen, so planes are wanted out to the screen corners at the 20 mile setting
MAX_AIRCRAFT = 100
LOOKUP_GAP_S = 1.0            # at most one adsbdb request per second
AIRCRAFT_TTL = 7 * 86400      # an airframe's type and owner do not change
ROUTE_TTL = 6 * 3600          # callsigns are reused on later flights
MISS_TTL = 3600               # unknown hex / callsign: ask again in an hour
UA = "clock-flights/1"


def http_json(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def dist_bearing(lat0, lon0, lat, lon):
    """(nautical miles, bearing degrees from north) from the centre to a point; flat-earth maths is fine at 250 nm or less."""
    dy = (lat - lat0) * NM_PER_DEG
    dx = (lon - lon0) * NM_PER_DEG * math.cos(math.radians(lat0))
    return math.hypot(dx, dy), (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def looks_like_flight(cs):
    """Airline callsigns are 3 letters then digits and maybe a letter (BAW123, EZY45AB). Registrations and odd tags are not looked up."""
    cs = cs.strip().upper()
    return 4 <= len(cs) <= 8 and cs[:3].isalpha() and cs[3].isdigit() and cs.isalnum()


def _place(p):
    if not isinstance(p, dict): return None
    out = {"iata": str(p.get("iata_code") or "")[:3], "icao": str(p.get("icao_code") or "")[:4],
           "city": str(p.get("municipality") or p.get("name") or "")[:40]}
    return out if (out["iata"] or out["icao"] or out["city"]) else None


class Flights:
    def __init__(self, lat, lon, radius_nm=DEFAULT_RADIUS_NM, source="https://api.adsb.lol/v2", fetch=http_json, ttl=10,
                 lookups=True, log=lambda *a: None, now=time.time, basemap_path=None):
        self.lat, self.lon = float(lat), float(lon)
        self.radius = max(1.0, min(250.0, float(radius_nm)))
        self.source = source.rstrip("/")
        self.fetch, self.ttl, self.lookups, self.log, self.now = fetch, ttl, lookups, log, now
        self.lock = threading.Lock()
        self.snap, self.snap_at = None, 0.0
        self.acache, self.rcache = {}, {}          # key -> (stored_at, value or None)
        self.todo = queue.Queue()
        self.queued = set()
        self.last_error = ""
        self.basemap_path = basemap_path

    def configured(self):
        return True

    def basemap_bytes(self):
        """The basemap JSON written by basemap.py, or None when it has not been built (the clock then just draws rings)."""
        try:
            if not self.basemap_path or os.path.getsize(self.basemap_path) > 3 * 1024 * 1024: return None
            with open(self.basemap_path, "rb") as f: return f.read()
        except OSError:
            return None

    # ----- positions -----
    def _poll(self):
        url = "%s/point/%.4f/%.4f/%d" % (self.source, self.lat, self.lon, int(math.ceil(self.radius)))
        raw = self.fetch(url)
        out = []
        for a in (raw.get("ac") or raw.get("aircraft") or []):
            if not isinstance(a, dict): continue
            lat, lon = _num(a.get("lat")), _num(a.get("lon"))
            if lat is None or lon is None: continue
            d, b = dist_bearing(self.lat, self.lon, lat, lon)
            if d > self.radius: continue
            alt = a.get("alt_baro")
            ground = alt == "ground"
            alt = _num(alt)
            cs = str(a.get("flight") or "").strip().upper()
            item = {"id": str(a.get("hex") or "").lower()[:8], "cs": cs, "lat": round(lat, 5), "lon": round(lon, 5),
                    "alt": None if ground else (None if alt is None else int(alt)), "gnd": ground,
                    "gs": _num(a.get("gs")) and int(a["gs"]), "trk": _num(a.get("track")) if _num(a.get("track")) is not None else _num(a.get("true_heading")),
                    "vr": _num(a.get("baro_rate")) if _num(a.get("baro_rate")) is not None else _num(a.get("geom_rate")),
                    "age": _num(a.get("seen_pos")) if _num(a.get("seen_pos")) is not None else 0,
                    "type": str(a.get("t") or "")[:8], "reg": str(a.get("r") or "")[:12], "d": round(d, 1), "b": round(b)}
            if not item["id"]: continue
            out.append(item)
        out.sort(key=lambda x: x["d"])
        return out[:MAX_AIRCRAFT]

    # ----- details (adsbdb) -----
    def _want(self, kind, key):
        cache = self.acache if kind == "a" else self.rcache
        ttl = AIRCRAFT_TTL if kind == "a" else ROUTE_TTL
        hit = cache.get(key)
        if hit is not None:
            ok_for = MISS_TTL if hit[1] is None else ttl
            if self.now() - hit[0] < ok_for: return
        if (kind, key) not in self.queued:
            self.queued.add((kind, key)); self.todo.put((kind, key))

    def lookup_one(self):
        """Do one queued adsbdb lookup. Returns False when the queue is empty."""
        try: kind, key = self.todo.get_nowait()
        except queue.Empty: return False
        try:
            if kind == "a":
                r = self.fetch("https://api.adsbdb.com/v0/aircraft/%s" % key)
                ac = (r.get("response") or {}) if isinstance(r, dict) else {}
                ac = ac.get("aircraft") if isinstance(ac, dict) else None
                val = None
                if isinstance(ac, dict):
                    val = {"ty": " ".join(x for x in (str(ac.get("manufacturer") or ""), str(ac.get("type") or "")) if x)[:50],
                           "op": str(ac.get("registered_owner") or "")[:50], "reg": str(ac.get("registration") or "")[:12]}
                self.acache[key] = (self.now(), val)
            else:
                r = self.fetch("https://api.adsbdb.com/v0/callsign/%s" % key)
                fr = (r.get("response") or {}) if isinstance(r, dict) else {}
                fr = fr.get("flightroute") if isinstance(fr, dict) else None
                val = None
                if isinstance(fr, dict):
                    al = fr.get("airline") if isinstance(fr.get("airline"), dict) else {}
                    val = {"air": str(al.get("name") or "")[:40], "from": _place(fr.get("origin")), "to": _place(fr.get("destination"))}
                self.rcache[key] = (self.now(), val)
        except urllib.error.HTTPError as e:
            (self.acache if kind == "a" else self.rcache)[key] = (self.now(), None)        # 404 = unknown; remember it for an hour
            if e.code not in (404, 400): self.log("adsbdb %s %s: HTTP %s" % (kind, key, e.code))
        except Exception as e:
            self.log("adsbdb %s %s: %s" % (kind, key, e))
        finally:
            self.queued.discard((kind, key))
        return True

    def worker(self):
        while True:
            if not self.lookup_one(): time.sleep(0.5); continue
            time.sleep(LOOKUP_GAP_S)

    def start_worker(self):
        threading.Thread(target=self.worker, daemon=True, name="flight-lookups").start()

    def _merge(self, ac):
        for a in ac:
            if self.lookups:
                self._want("a", a["id"])
                if a["cs"] and looks_like_flight(a["cs"]): self._want("r", a["cs"])
            hit = self.acache.get(a["id"])
            if hit and hit[1]:
                a["ty"], a["op"] = hit[1]["ty"], hit[1]["op"]
                if not a["reg"]: a["reg"] = hit[1]["reg"]
            rh = self.rcache.get(a["cs"]) if a["cs"] else None
            if rh and rh[1]:
                a["air"], a["from"], a["to"] = rh[1]["air"], rh[1]["from"], rh[1]["to"]
        return ac

    # ----- what the clock gets -----
    def snapshot(self):
        with self.lock:
            t = self.now()
            if self.snap is None or t - self.snap_at >= self.ttl:
                try:
                    ac = self._poll()
                    self.snap_at, self.last_error = t, ""
                    self.snap = {"t": int(t), "lat": round(self.lat, 4), "lon": round(self.lon, 4), "nm": self.radius, "ac": ac}
                except Exception as e:
                    self.last_error = "flight data not reachable"
                    self.log("flights poll: %s" % e)
                    if self.snap is None: raise
            snap = dict(self.snap); snap["ac"] = self._merge([dict(a) for a in self.snap["ac"]])
            snap["since"] = round(max(0.0, t - self.snap_at), 1)          # seconds since the positions were fetched: the clock adds this to each aircraft's own age
            if self.last_error: snap["error"] = self.last_error; snap["stale"] = True
            return snap


def _coord(v):
    """A decimal-degree number from text, forgiving a degree sign, quotes and spaces; None when it is not one."""
    try: return float(str(v).strip().strip("\"'").replace("\u00b0", "").strip())
    except ValueError: return None


def from_env(env, log=lambda *a: None):
    """A Flights from FLIGHTS_* variables, or None. Unset is silent (flights are simply off); set but unusable says why in the log."""
    raw_lat, raw_lon = env.get("FLIGHTS_LAT", ""), env.get("FLIGHTS_LON", "")
    if not str(raw_lat).strip() and not str(raw_lon).strip(): return None
    lat, lon = _coord(raw_lat), _coord(raw_lon)
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        log("flights OFF: FLIGHTS_LAT and FLIGHTS_LON must both be decimal degrees (for example 51.23 and -1.50), latitude -90..90, longitude -180..180")
        return None
    return Flights(lat, lon, float(env.get("FLIGHTS_RADIUS_NM", "") or DEFAULT_RADIUS_NM), env.get("FLIGHTS_SOURCE", "https://api.adsb.lol/v2"),
                   lookups=env.get("FLIGHTS_LOOKUPS", "1") != "0", log=log,
                   basemap_path=os.path.expanduser(env.get("FLIGHTS_BASEMAP") or "~/work/clock-voice/basemap.json"))
