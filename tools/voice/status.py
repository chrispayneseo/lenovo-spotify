"""What the clock's Status page shows ("are things working"): traffic lights for the internet, the Dell, the clock, Home Assistant and the media
apps, who is home, broadband numbers, Dell health and the clock's own health. Standard library only, read-only.

Home Assistant REST (GET /api/states, Bearer token) is written from public descriptions and is NOT yet checked against the live instance: after
setting it up, compare `curl .../home/status` with Home Assistant's Developer tools > States. The token goes only in a header and never appears in
the answer or the log. If Home Assistant is unreachable or rejects the token, its light is red and everything derived from it (presence, the
internet light) is "unknown", never a made-up "0 home" or "all good".
"""
import glob, json, shutil, socket, subprocess, threading, time
from media import Rejected, http as default_http

RANK = {"ok": 0, "warn": 1, "bad": 2}
CLOCK_SILENT_S = 15 * 60
KEYS_INT = ("storagePct", "wifiDbm", "lastUpdateCheck", "uptimeS")


def probe_internet(targets=("1.1.1.1", "8.8.8.8"), port=443, timeout=2.0, connect=socket.create_connection, timer=time.monotonic):
    """Can the Dell reach the internet? Opens (and at once closes) a TCP connection to well-known public addresses; no data is sent.
    Returns (True, milliseconds to connect) for the first one that answers, or (False, None) when none does."""
    for host in targets:
        t0 = timer()
        try: sock = connect((host, port), timeout)
        except OSError: continue
        ms = (timer() - t0) * 1000.0
        try: sock.close()
        except OSError: pass
        return True, round(ms, 1)
    return False, None


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(t))


def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None


class HomeAssistant:
    def __init__(self, url, token, http=default_http):
        self.url, self.token, self.http = url.rstrip("/"), token, http

    def states(self):
        """{entity_id: {state, last_changed, attributes}}. Raises Rejected (401/403) or RuntimeError("not reachable")."""
        try:
            code, body, _ = self.http("GET", self.url + "/api/states", {"Authorization": "Bearer " + self.token, "Accept": "application/json"})
        except OSError: raise RuntimeError("not reachable")
        if code in (401, 403): raise Rejected()
        if code != 200: raise RuntimeError("not reachable")
        try: rows = json.loads(body.decode("utf-8", "replace"))
        except ValueError: raise RuntimeError("not reachable")
        return {r["entity_id"]: {"state": r.get("state"), "last_changed": r.get("last_changed"), "attributes": r.get("attributes") or {}}
                for r in rows if isinstance(r, dict) and "entity_id" in r}


class ClockHealth:
    """What the clock last pushed about itself (POST /home/clock). Only five known scalar keys are kept."""
    def __init__(self): self.data, self.at = None, 0.0

    def update(self, d, now):
        if not isinstance(d, dict): return
        out = {}
        for k in KEYS_INT:
            v = d.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool): out[k] = int(v)
        if isinstance(d.get("version"), str): out["version"] = d["version"][:40]
        self.data, self.at = out, now

    def view(self, now):
        if self.data is None: return None
        return dict(self.data, age=int(now - self.at))


def dell_health(path="/", meminfo="/proc/meminfo", thermal="/sys/class/thermal/thermal_zone*/temp", failed_cmd=("systemctl", "--user", "--failed", "--no-legend", "--plain")):
    out = {"diskPct": None, "memPct": None, "tempC": None, "failed": []}
    try:
        u = shutil.disk_usage(path); out["diskPct"] = int(round(100.0 * u.used / u.total))
    except (OSError, ZeroDivisionError): pass
    try:
        kv = {}
        for line in open(meminfo):
            k, _, v = line.partition(":"); kv[k] = int(v.split()[0])
        out["memPct"] = int(round(100.0 * (kv["MemTotal"] - kv["MemAvailable"]) / kv["MemTotal"]))
    except (OSError, ValueError, KeyError, IndexError, ZeroDivisionError): pass
    temps = []
    for f in glob.glob(thermal):
        try: temps.append(int(open(f).read().strip()) / 1000.0)
        except (OSError, ValueError): pass
    if temps: out["tempC"] = max(temps)
    try:
        r = subprocess.run(list(failed_cmd), capture_output=True, text=True, timeout=3)
        out["failed"] = [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()][:5] if r.returncode == 0 else []
    except (OSError, subprocess.SubprocessError, IndexError): pass
    return out


def evaluate(p, th):
    """Pure rules: parts -> {"lights": [...], "overall": ok|warn|bad}. See the module docstring of the plan for the thresholds."""
    L = []
    def add(i, label, state, note): L.append({"id": i, "label": label, "state": state, "note": note})
    bb = p.get("broadband")
    if not bb or bb.get("up") is None: add("internet", "Internet", "unknown", "No data")
    elif bb["up"]: add("internet", "Internet", "ok", "Online")
    else: add("internet", "Internet", "bad", "Down")
    d = p["dell"]
    if d["failed"]: add("dell", "Dell", "bad", "Failed: " + ", ".join(d["failed"]))
    elif d["tempC"] is not None and d["tempC"] >= th["temp_warn"]: add("dell", "Dell", "bad", "Hot, %d°C" % d["tempC"])
    elif d["diskPct"] is not None and d["diskPct"] >= th["disk_bad"]: add("dell", "Dell", "bad", "Disk %d%% full" % d["diskPct"])
    elif d["diskPct"] is not None and d["diskPct"] >= th["disk_warn"]: add("dell", "Dell", "warn", "Disk %d%% full" % d["diskPct"])
    else: add("dell", "Dell", "ok", "Healthy")
    c = p.get("clock")
    if c is None: add("clock", "Clock", "unknown", "Not reporting yet")
    elif c["age"] > CLOCK_SILENT_S: add("clock", "Clock", "warn", "Last heard %d min ago" % (c["age"] // 60))
    elif c.get("storagePct", 0) >= th["clock_storage_warn"]: add("clock", "Clock", "warn", "Storage %d%% full" % c["storagePct"])
    else: add("clock", "Clock", "ok", "Healthy")
    add("ha", "Home Assistant", {"ok": "ok", "off": "unknown"}.get(p["ha"], "bad"),
        {"ok": "Connected", "off": "Not set up", "rejected": "Token rejected", "unreachable": "Not reachable"}[p["ha"]])
    errs, conf = p["media"]["errors"], set(p["media"]["configured"])
    def media_light(i, label, names):
        have = [n for n in names if n in conf]
        if not have: add(i, label, "unknown", "Not set up")
        else:
            bad = [errs[n] for n in have if n in errs]
            if bad: add(i, label, "bad", "Login rejected" if "rejected" in bad else "Not reachable")
            else: add(i, label, "ok", "Running")
    media_light("plex", "Plex", ["plex"]); media_light("qbit", "qBittorrent", ["qbittorrent"]); media_light("arr", "Sonarr/Radarr", ["sonarr", "radarr"])
    worst = max((2 if x["state"] == "bad" else 1 if x["state"] == "warn" or (x["state"] == "unknown" and x["id"] == "clock") else 0) for x in L)
    return {"lights": L, "overall": ("ok", "warn", "bad")[worst]}


class Status:
    def __init__(self, cfg, ha, clock_health, media_probe, dell=dell_health, clock=time.time, ttl=30, net=None):
        self.cfg, self.ha, self.ch, self.probe, self.dell, self.clock, self.ttl, self.net = cfg, ha, clock_health, media_probe, dell, clock, ttl, net
        self._net_up, self._net_since = None, None          # the Dell's own internet check, and when it last changed
        self.lock, self.cache, self.cache_at = threading.Lock(), None, 0.0

    def _broadband(self, states, now):
        """Internet state. The Dell's own check (net) wins; the router sensor in Home Assistant is the fallback, and a source of ping/speed numbers."""
        r = self.cfg.get("roles", {})
        ha = states.get(r.get("broadband_up", ""))
        ha_up = {"on": True, "off": False}.get(ha["state"]) if ha else None
        res = self.net() if self.net else None
        up, ping = (res if res is not None else (None, None))
        if res is not None:
            if self._net_up is not None and up != self._net_up: self._net_since = now
            self._net_up = up
        if up is None: up = ha_up
        if up is None: return None
        if ha_up is not None and ha_up == up and ha.get("last_changed"): since = ha["last_changed"]
        else: since = iso(self._net_since) if res is not None and self._net_since is not None else None
        ping_ha = num((states.get(r.get("broadband_ping", "")) or {}).get("state"))
        return {"up": up, "pingMs": ping_ha if ping_ha is not None else ping,
                "downMbps": num((states.get(r.get("broadband_down", "")) or {}).get("state")), "lastOutage": since}

    def _home(self, states):
        people = []
        for eid in self.cfg.get("people", []):
            e = states.get(eid)
            if e: people.append({"name": str(e["attributes"].get("friendly_name") or eid), "home": e["state"] == "home"})
        if not people: return {"unknown": True}
        return {"home": sum(1 for x in people if x["home"]), "total": len(people), "people": people}

    def snapshot(self):
        with self.lock:
            now = self.clock()
            if self.cache is not None and now - self.cache_at < self.ttl: return self.cache
            states, ha_state = {}, "off"
            if self.ha is not None:
                try: states, ha_state = self.ha.states(), "ok"
                except Rejected: ha_state = "rejected"
                except RuntimeError: ha_state = "unreachable"
            bb = self._broadband(states if ha_state == "ok" else {}, now)
            dell, clock = self.dell(), self.ch.view(now)
            r = evaluate({"ha": ha_state, "broadband": bb, "dell": dell, "clock": clock, "media": self.probe()}, self.cfg["thresholds"])
            out = {"t": int(now), "lights": r["lights"], "overall": r["overall"],
                   "home": self._home(states) if ha_state == "ok" else {"unknown": True}, "broadband": bb, "dell": dell, "clock": clock}
            self.cache, self.cache_at = out, now
            return out
