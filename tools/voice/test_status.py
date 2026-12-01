import json, os, sys, time
os.environ["TZ"] = "UTC"; time.tzset()
sys.path.insert(0, ".")
import status as st

fails = 0
def check(name, cond):
    global fails
    print(("ok   " if cond else "FAIL ") + name)
    if not cond: fails += 1

TH = {"disk_warn": 80, "disk_bad": 92, "clock_storage_warn": 80, "temp_warn": 75}
OKDELL = {"diskPct": 40, "memPct": 50, "tempC": 50.0, "failed": []}
OKCLOCK = {"storagePct": 10, "wifiDbm": -50, "version": "2.5.0", "lastUpdateCheck": 1, "uptimeS": 99, "age": 30}
def parts(**kw):
    p = {"ha": "ok", "broadband": {"up": True}, "dell": OKDELL, "clock": OKCLOCK, "media": {"errors": {}, "configured": ["sonarr", "radarr", "qbittorrent", "plex"]}}
    p.update(kw); return p
def light(r, i): return next(x for x in r["lights"] if x["id"] == i)

r = st.evaluate(parts(), TH)
check("all good: every light ok, overall ok, fixed order", [x["id"] for x in r["lights"]] == ["internet", "dell", "clock", "ha", "plex", "qbit", "arr"]
      and all(x["state"] == "ok" for x in r["lights"]) and r["overall"] == "ok")
check("internet down -> bad", light(st.evaluate(parts(broadband={"up": False}), TH), "internet")["state"] == "bad")
check("dell disk 80% -> warn, 92% -> bad", light(st.evaluate(parts(dell=dict(OKDELL, diskPct=80)), TH), "dell")["state"] == "warn"
      and light(st.evaluate(parts(dell=dict(OKDELL, diskPct=92)), TH), "dell")["state"] == "bad")
check("dell hot or failed service -> bad", light(st.evaluate(parts(dell=dict(OKDELL, tempC=75.0)), TH), "dell")["state"] == "bad"
      and light(st.evaluate(parts(dell=dict(OKDELL, failed=["alfred.service"])), TH), "dell")["state"] == "bad")
check("dell fields missing (None) -> ok, not a crash", light(st.evaluate(parts(dell={"diskPct": None, "memPct": None, "tempC": None, "failed": []}), TH), "dell")["state"] == "ok")
check("clock storage 80% -> warn", light(st.evaluate(parts(clock=dict(OKCLOCK, storagePct=80)), TH), "clock")["state"] == "warn")
check("clock never reported -> unknown, overall warn", light(st.evaluate(parts(clock=None), TH), "clock")["state"] == "unknown" and st.evaluate(parts(clock=None), TH)["overall"] == "warn")
check("clock silent 16 min -> warn", light(st.evaluate(parts(clock=dict(OKCLOCK, age=16 * 60)), TH), "clock")["state"] == "warn")
check("HA rejected / unreachable -> ha bad, internet unknown", [light(st.evaluate(parts(ha=x, broadband=None), TH), "ha")["state"] for x in ("rejected", "unreachable")] == ["bad", "bad"]
      and light(st.evaluate(parts(ha="rejected", broadband=None), TH), "internet")["state"] == "unknown")
check("HA not configured -> unknown, overall unaffected", light(st.evaluate(parts(ha="off", broadband=None), TH), "ha")["state"] == "unknown" and st.evaluate(parts(ha="off", broadband=None), TH)["overall"] == "ok")
check("media errors -> that light bad", light(st.evaluate(parts(media={"errors": {"plex": "not reachable", "qbittorrent": "rejected"}, "configured": ["plex", "qbittorrent", "sonarr"]}), TH), "plex")["state"] == "bad"
      and light(st.evaluate(parts(media={"errors": {"qbittorrent": "rejected"}, "configured": ["qbittorrent"]}), TH), "qbit")["note"] == "Login rejected")
check("arr bad if sonarr OR radarr errors; unknown if neither configured", light(st.evaluate(parts(media={"errors": {"radarr": "not reachable"}, "configured": ["sonarr", "radarr"]}), TH), "arr")["state"] == "bad"
      and light(st.evaluate(parts(media={"errors": {}, "configured": ["plex"]}), TH), "arr")["state"] == "unknown")
check("worst wins: warn + bad -> bad", st.evaluate(parts(dell=dict(OKDELL, diskPct=85), broadband={"up": False}), TH)["overall"] == "bad")

# ClockHealth
ch = st.ClockHealth()
check("never received -> None", ch.view(1000) is None)
ch.update({"storagePct": 12, "wifiDbm": -61, "version": "2.5.0-home", "lastUpdateCheck": 1700000000000, "uptimeS": 5, "token": "x", "nested": {"a": 1}, "list": [1], "flag": True}, 1000)
v = ch.view(1060)
check("clock health keeps only the five known scalar keys, adds age", set(v) == {"storagePct", "wifiDbm", "version", "lastUpdateCheck", "uptimeS", "age"} and v["age"] == 60)
ch.update({"storagePct": "lots", "version": "x" * 500}, 1100)
check("wrong types dropped, long strings clipped", "storagePct" not in ch.view(1100) and len(ch.view(1100)["version"]) <= 40)

# dell_health
d = st.dell_health("/", meminfo="/nonexistent/meminfo", thermal="/nonexistent/thermal*/temp", failed_cmd=["/nonexistent/systemctl"])
check("dell_health survives missing /proc, thermal and systemctl", isinstance(d["diskPct"], int) and d["memPct"] is None and d["tempC"] is None and d["failed"] == [])
d2 = st.dell_health("/")
check("dell_health on this machine returns the four keys", set(d2) == {"diskPct", "memPct", "tempC", "failed"} and 0 <= d2["diskPct"] <= 100)

# HomeAssistant + Status, fake transport
STATES = [
    {"entity_id": "binary_sensor.wan", "state": "on", "last_changed": "2026-12-01T10:00:00+00:00", "attributes": {}},
    {"entity_id": "sensor.ping", "state": "12.5", "last_changed": "x", "attributes": {}},
    {"entity_id": "sensor.down", "state": "unavailable", "last_changed": "x", "attributes": {}},
    {"entity_id": "person.a", "state": "home", "last_changed": "x", "attributes": {"friendly_name": "Chris"}},
    {"entity_id": "person.b", "state": "not_home", "last_changed": "x", "attributes": {"friendly_name": "Sam"}},
    {"entity_id": "person.c", "state": "home", "last_changed": "x", "attributes": {}}]
class Net:
    def __init__(self, code=200): self.code, self.calls = code, []
    def __call__(self, method, url, headers, post=None):
        self.calls.append((url, headers))
        if self.code == 0: raise OSError("down")
        return self.code, json.dumps(STATES).encode(), {}
CFG = {"ha": {"url": "http://192.168.0.20:8123", "token": "ha-secret-token"}, "roles": {"broadband_up": "binary_sensor.wan", "broadband_ping": "sensor.ping", "broadband_down": "sensor.down"},
       "people": ["person.a", "person.b", "person.c", "person.gone"], "thresholds": TH, "services": {}}
class Clock:
    t = 1_800_000_000.0
    def __call__(self): return self.t
probe = lambda: {"errors": {}, "configured": ["plex"]}
def make(code=200):
    net = Net(code); chh = st.ClockHealth(); chh.update({"storagePct": 5}, Clock.t)
    return st.Status(CFG, st.HomeAssistant(CFG["ha"]["url"], CFG["ha"]["token"], http=net), chh, probe, dell=lambda: OKDELL, clock=Clock(), ttl=30), net
S, net = make()
snap = S.snapshot()
check("people from person.* states: 2 of 3 (an entity that does not exist is skipped)", snap["home"] == {"home": 2, "total": 3, "people": [{"name": "Chris", "home": True}, {"name": "Sam", "home": False}, {"name": "person.c", "home": True}]})
check("broadband: up, ping as a number, unavailable -> None, last change kept", snap["broadband"] == {"up": True, "pingMs": 12.5, "downMbps": None, "lastOutage": "2026-12-01T10:00:00+00:00"})
check("token sent as a Bearer header only", net.calls[0][1].get("Authorization") == "Bearer ha-secret-token" and "ha-secret-token" not in net.calls[0][0])
check("overall ok and no secret in the answer", snap["overall"] == "ok" and "ha-secret-token" not in json.dumps(snap))
n = len(net.calls); S.snapshot()
check("answer cached for ttl", len(net.calls) == n)
S401, _ = make(401); s401 = S401.snapshot()
check("HA 401 -> ha bad, presence unknown (not '0 of 3'), internet unknown", light(s401, "ha")["state"] == "bad" and s401["home"] == {"unknown": True} and light(s401, "internet")["state"] == "unknown" and s401["overall"] == "bad")
S0, _ = make(0); s0 = S0.snapshot()
check("HA unreachable -> ha bad, presence unknown", light(s0, "ha")["note"] != light(s401, "ha")["note"] and s0["home"] == {"unknown": True})

# ---- the Dell checks the internet itself (so a dead router sensor in Home Assistant does not blank the broadband card)
class T:
    t = 0.0
    def __call__(self): return self.t
def fake_connect(ok_hosts, tm=None, cost=0.0123):
    def connect(addr, timeout):
        if addr[0] not in ok_hosts: raise OSError("unreachable")
        if tm: tm.t += cost
        return type("S", (), {"close": lambda self: None})()
    return connect
tm = T()
check("probe: first target answers -> up, latency in ms", st.probe_internet(("a", "b"), connect=fake_connect({"a"}, tm), timer=tm) == (True, 12.3))
check("probe: first fails, second answers -> up", st.probe_internet(("a", "b"), connect=fake_connect({"b"}, tm), timer=tm)[0] is True)
check("probe: all fail -> (False, None)", st.probe_internet(("a", "b"), connect=fake_connect(set()), timer=tm) == (False, None))

STATES_DEAD = [dict(e, state="unavailable") if e["entity_id"] == "binary_sensor.wan" else e for e in STATES]
class NetH(Net):
    def __call__(self, method, url, headers, post=None):
        self.calls.append((url, headers)); return 200, json.dumps(STATES_DEAD).encode(), {}
def make_net(net, code=200, http=None):
    chh = st.ClockHealth(); chh.update({"storagePct": 5}, Clock.t)
    return st.Status(CFG, st.HomeAssistant(CFG["ha"]["url"], CFG["ha"]["token"], http=http or Net(code)), chh, probe, dell=lambda: OKDELL, clock=Clock(), ttl=30, net=net), None
Sx, _ = make_net(lambda: (True, 14.2), http=NetH()); sx = Sx.snapshot()
check("router sensor unavailable but the probe says up: internet ok", light(sx, "internet")["state"] == "ok" and sx["broadband"]["up"] is True)
check("a Home Assistant ping sensor, when configured, wins over the Dell's own ping", sx["broadband"]["pingMs"] == 12.5)
CFG_NOPING = dict(CFG, roles={"broadband_up": "binary_sensor.wan"})
chh3 = st.ClockHealth(); chh3.update({"storagePct": 5}, Clock.t)
sn = st.Status(CFG_NOPING, st.HomeAssistant(CFG["ha"]["url"], CFG["ha"]["token"], http=NetH()), chh3, probe, dell=lambda: OKDELL, clock=Clock(), ttl=30, net=lambda: (True, 14.2)).snapshot()
check("no ping sensor (the real setup): the Dell's own connect time is the ping", sn["broadband"]["pingMs"] == 14.2 and sn["broadband"]["downMbps"] is None)
Sx, _ = make_net(lambda: (True, 9.0), code=401); sx = Sx.snapshot()
check("HA token rejected but the probe says up: internet ok, presence still unknown", light(sx, "internet")["state"] == "ok" and light(sx, "ha")["state"] == "bad" and sx["home"] == {"unknown": True})
Sx, _ = make_net(lambda: (False, None)); sx = Sx.snapshot()
check("HA sensor says on but the probe says down: internet bad (the probe wins)", light(sx, "internet")["state"] == "bad" and sx["broadband"]["up"] is False)
Sx, _ = make_net(lambda: None, http=NetH()); sx = Sx.snapshot()
check("probe gives no answer and the sensor is unavailable: No data, as before", light(sx, "internet")["state"] == "unknown" and sx["broadband"] is None)
# transitions are remembered when the router sensor cannot say when it changed
seq = [(True, 10.0), (False, None), (True, 11.0)]; clk = Clock(); clk.t = 1_800_000_000.0
chh2 = st.ClockHealth(); chh2.update({"storagePct": 5}, clk.t)
Sy = st.Status(CFG, st.HomeAssistant(CFG["ha"]["url"], CFG["ha"]["token"], http=NetH()), chh2, probe, dell=lambda: OKDELL, clock=clk, ttl=1, net=lambda: seq.pop(0))
a = Sy.snapshot()["broadband"]; clk.t += 100; b = Sy.snapshot()["broadband"]; clk.t += 100; c = Sy.snapshot()["broadband"]
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(t))
check("lastOutage: unknown at first, then the moment it went down, then the moment it came back", a["lastOutage"] is None and b["lastOutage"] == iso(1_800_000_100.0) and c["lastOutage"] == iso(1_800_000_200.0))
print("status tests %s" % ("ok" if not fails else "FAILED (%d)" % fails))
sys.exit(1 if fails else 0)
