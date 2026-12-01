import json, os, sys, tempfile
sys.path.insert(0, ".")
import homecfg as h

fails = 0
def check(name, cond):
    global fails
    print(("ok   " if cond else "FAIL ") + name)
    if not cond: fails += 1

d = tempfile.mkdtemp()
def write(obj, name="home.json"):
    p = os.path.join(d, name)
    with open(p, "w") as f: f.write(obj if isinstance(obj, str) else json.dumps(obj))
    return p

GOOD = {"ha": {"url": "http://192.168.0.20:8123", "token_env": "HA_TOKEN"},
        "roles": {"broadband_up": "binary_sensor.wan"}, "people": ["person.a", "person.b"],
        "services": {"sonarr": {"url": "http://192.168.0.21:8989", "key_env": "SONARR_KEY"},
                     "qbittorrent": {"url": "http://192.168.0.21:8080", "user_env": "QB_USER", "pass_env": "QB_PASS"},
                     "plex": {"url": "http://192.168.0.21:32400", "token_env": "PLEX_TOKEN"}},
        "thresholds": {"disk_warn": 70}}
ENV = {"HA_TOKEN": "ha-secret-value", "SONARR_KEY": "sonarr-secret-value", "QB_USER": "qbuser-secret", "QB_PASS": "qbpass-secret", "PLEX_TOKEN": "plex-secret-value"}

logs = []
cfg = h.load(ENV, write(GOOD), log=logs.append)
check("valid file resolves secrets from env", cfg and cfg["ha"] == {"url": "http://192.168.0.20:8123", "token": "ha-secret-value"}
      and cfg["services"]["sonarr"] == {"url": "http://192.168.0.21:8989", "key": "sonarr-secret-value"}
      and cfg["services"]["qbittorrent"]["user"] == "qbuser-secret" and cfg["services"]["qbittorrent"]["password"] == "qbpass-secret"
      and cfg["services"]["plex"]["token"] == "plex-secret-value")
check("roles and people carried over", cfg and cfg["roles"] == {"broadband_up": "binary_sensor.wan"} and cfg["people"] == ["person.a", "person.b"])
check("thresholds merge with defaults", cfg and cfg["thresholds"]["disk_warn"] == 70 and cfg["thresholds"]["disk_bad"] == 92
      and cfg["thresholds"]["clock_storage_warn"] == 80 and cfg["thresholds"]["temp_warn"] == 75)

logs = []
env2 = dict(ENV); del env2["SONARR_KEY"]
cfg2 = h.load(env2, write(GOOD), log=logs.append)
check("missing env var drops that service", cfg2 and "sonarr" not in cfg2["services"] and "plex" in cfg2["services"])
check("...and logs the variable NAME, not a value", any("SONARR_KEY" in l for l in logs) and not any(v in l for l in logs for v in ENV.values()))

logs = []
check("no file -> None, silent", h.load({}, os.path.join(d, "nope.json"), log=logs.append) is None and logs == [])
check("bad JSON -> None + log", h.load(ENV, write("{not json", "bad.json"), log=logs.append) is None and len(logs) == 1)

logs = []
pub = json.loads(json.dumps(GOOD)); pub["services"]["plex"]["url"] = "http://8.8.8.8:32400"
cfg3 = h.load(ENV, write(pub, "pub.json"), log=logs.append)
check("public IP url refused (that service dropped)", cfg3 and "plex" not in cfg3["services"] and "sonarr" in cfg3["services"])
host = json.loads(json.dumps(GOOD)); host["services"]["plex"]["url"] = "http://nas.local:32400"
check("hostname refused unless allow_hostnames", "plex" not in h.load(ENV, write(host, "host.json"))["services"])
host["allow_hostnames"] = True
check("hostname accepted with allow_hostnames", "plex" in h.load(ENV, write(host, "host2.json"))["services"])
bad = json.loads(json.dumps(GOOD)); bad["ha"]["url"] = "ftp://192.168.0.20"
check("non-http scheme refused (ha off)", h.load(ENV, write(bad, "ftp.json"))["ha"] is None)
check("HOME_CONFIG env var selects the file", h.load(dict(ENV, HOME_CONFIG=write(GOOD, "viaenv.json")))["people"] == ["person.a", "person.b"])

loc = json.loads(json.dumps(GOOD)); loc["services"]["sonarr"]["url"] = "http://localhost:8989"; loc["services"]["plex"]["url"] = "http://localhost.evil.example:32400"
cl = h.load(ENV, write(loc, "loc.json"))
check("localhost is accepted without allow_hostnames", cl and cl["services"]["sonarr"]["url"] == "http://localhost:8989")
check("a name that only starts with localhost is not", cl and "plex" not in cl["services"])
check("internet_check defaults to on", cfg["internet_check"] is True)
off = json.loads(json.dumps(GOOD)); off["internet_check"] = False
check("internet_check can be switched off", h.load(ENV, write(off, "off.json"))["internet_check"] is False)
print("home config tests %s" % ("ok" if not fails else "FAILED (%d)" % fails))
sys.exit(1 if fails else 0)
