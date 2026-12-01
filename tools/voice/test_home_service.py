import json, os, sys, tempfile, threading, urllib.request, urllib.error, http.client
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clock_voice_service as s, media as m, status as st

fails = 0
def check(name, cond):
    global fails
    print(("ok   " if cond else "FAIL ") + name)
    if not cond: fails += 1

TOK = "t" * 20
class Stub:
    name = "stub"
    def transcribe(self, pcm): return ""
d = tempfile.mkdtemp(); db = os.path.join(d, "i.sqlite3")

def start(**kw):
    logs = []
    srv = s.make_server(TOK, Stub(), db, "127.0.0.1", 0, log=logs.append, **kw)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    def call(path, data=None, tok=TOK):
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, method="POST" if data is not None else "GET", headers={"X-Token": tok})
        try:
            with urllib.request.urlopen(r) as x: raw = x.read(); return x.status, json.loads(raw), raw
        except urllib.error.HTTPError as e: raw = e.read(); return e.code, json.loads(raw), raw
    return call, logs, srv

class Counting:
    def __init__(self, snap): self.snap, self.n = snap, 0
    def snapshot(self): self.n += 1; return self.snap
MEDIA = {"t": 1, "looking": [{"title": "Severance S03", "note": "searching"}], "downloading": {"items": [], "more": 0, "speed": 0}, "plex": [], "errors": {}, "ages": {}}
STATUS = {"t": 1, "lights": [], "overall": "ok", "home": {"unknown": True}, "broadband": None, "dell": {}, "clock": None}

call, logs, _ = start()
check("nothing set up: /home/media, /home/status, /home?check=1 are 404", [call(p)[0] for p in ("/home/media", "/home/status", "/home?check=1")] == [404, 404, 404] and call("/home/media")[1] == {"error": "home not set up"})
call, logs, _ = start(media=Counting(MEDIA), status=None)
check("media only: /home/media served, /home/status 404, check says media only", call("/home/media")[1] == MEDIA and call("/home/status")[0] == 404 and call("/home?check=1")[1] == {"exists": True, "media": True, "status": False})

cm, cs, ch = Counting(MEDIA), Counting(STATUS), st.ClockHealth()
call, logs, _ = start(media=cm, status=cs, clock_health=ch)
check("token required (401) on every home endpoint", [call(p, tok="x")[0] for p in ("/home/media", "/home/status", "/home?check=1")] == [401, 401, 401] and call("/home/clock", b"{}", tok="x")[0] == 401)
check("/home?check=1 asks no provider", call("/home?check=1")[1] == {"exists": True, "media": True, "status": True} and cm.n == 0 and cs.n == 0)
check("media and status served as the module's snapshot", call("/home/media")[1] == MEDIA and call("/home/status")[1] == STATUS and cm.n == 1 and cs.n == 1)
r = call("/home/clock", json.dumps({"storagePct": 12, "wifiDbm": -60, "version": "2.5.0", "lastUpdateCheck": 5, "uptimeS": 9, "token": "leak"}).encode())
v = ch.view(__import__("time").time())
check("POST /home/clock reaches ClockHealth (known keys only)", r[0] == 200 and r[1] == {"ok": True} and v["storagePct"] == 12 and "token" not in v)
check("bad JSON -> 400, oversized -> 413", call("/home/clock", b"{nope")[0] == 400 and call("/home/clock", b"x" * 2000)[0] == 413)
check("unknown /home path -> 404", call("/home/nope")[0] == 404)
call2, _, _ = start(media=cm, status=cs)
check("POST /home/clock with no ClockHealth -> 404", call2("/home/clock", b"{}")[0] == 404)

class Boom:
    def snapshot(self): raise RuntimeError("secret detail from inside")
call, logs, _ = start(media=Boom(), status=Boom())
a, b = call("/home/media"), call("/home/status")
check("an unexpected error -> 502 with a generic message, detail not leaked", a[0] == 502 and b[0] == 502 and a[1] == {"error": "not reachable"} and b"secret detail" not in a[2] and not any("secret detail" in l for l in logs))

SECRETS = ["ha-secret-tok", "son-secret-key", "plex-secret-tok"]
CFG = {"ha": {"url": "http://192.168.0.20:8123", "token": SECRETS[0]}, "roles": {}, "people": [], "thresholds": {"disk_warn": 80, "disk_bad": 92, "clock_storage_warn": 80, "temp_warn": 75},
       "services": {"sonarr": {"url": "http://192.168.0.5:8989", "key": SECRETS[1]}, "plex": {"url": "http://192.168.0.5:32400", "token": SECRETS[2]}}}
def net(method, url, headers, post=None):
    if ":32400" in url: raise OSError("connect failed, token=" + SECRETS[2])        # an exception message that contains a secret
    if "/api/states" in url: return 401, b"{}", {}
    return 200, b'{"records": []}', {}
logs2 = []
real_m = m.Media(CFG, http=net, log=logs2.append)
probe = lambda: {"errors": real_m.snapshot()["errors"], "configured": list(CFG["services"])}
real_s = st.Status(CFG, st.HomeAssistant(CFG["ha"]["url"], CFG["ha"]["token"], http=net), st.ClockHealth(), probe, dell=lambda: {"diskPct": 1, "memPct": 1, "tempC": None, "failed": []})
call, logs, _ = start(media=real_m, status=real_s)
bodies = [call(p)[2] for p in ("/home/media", "/home/status", "/home?check=1")]
check("real modules: Plex down + HA rejected show up as errors/lights", json.loads(bodies[0])["errors"] == {"plex": "not reachable"} and any(x["id"] == "ha" and x["state"] == "bad" for x in json.loads(bodies[1])["lights"]))
check("no configured secret in any response body or any log line", not any(sec.encode() in b for b in bodies for sec in SECRETS) and not any(sec in l for l in logs + logs2 for sec in SECRETS))
print("home service tests %s" % ("ok" if not fails else "FAILED (%d)" % fails))
sys.exit(1 if fails else 0)
