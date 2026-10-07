import json, os, sys, threading, urllib.request, urllib.error, tempfile, sqlite3
sys.path.insert(0, os.path.dirname(__file__))
import pocketcasts_client as pc, clock_voice_service as s

ok = 0
def check(name, cond):
    global ok
    assert cond, name; ok += 1

calls = []; state = {"logins": 0, "expire": False, "fail": False}
def fake(method, url, headers, body):
    path = url.replace(pc.API, ""); calls.append(path)
    if state["fail"]: return 500, None
    if path == "/user/login":
        state["logins"] += 1
        return (200, {"token": "tok%d" % state["logins"], "uuid": "u"}) if json.loads(json.dumps(1)) and b"email=" in body else (400, None)
    if headers.get("Authorization") != "Bearer tok%d" % state["logins"] or state["expire"]:
        state["expire"] = False; return 401, None
    if path == "/user/podcast/list": return 200, {"podcasts": [{"uuid": "p1", "title": "Show One"}, {"uuid": "p2", "title": "Show Two"}]}
    if path == "/user/in_progress": return 200, {"episodes": [
        {"uuid": "e1", "title": "Ep one", "podcastUuid": "p1", "duration": 3600, "playedUpTo": 1200, "playingStatus": 2},
        {"uuid": "e2", "title": "Done ep", "podcastUuid": "p2", "duration": 100, "playedUpTo": 100, "playingStatus": 3},
        {"uuid": "e3", "title": "Ep three", "podcastUuid": "p2", "duration": None, "playedUpTo": None, "playingStatus": 2}]}
    if path == "/up_next/list": return 200, {"episodes": {"n1": {"title": "Next one", "podcast": "p2"}, "n2": {"podcast": "p1"}}}
    if path == "/user/episode": return 200, {"title": "Looked up", "podcastUuid": "p1"}
    return 404, None

t = [1000.0]
c = pc.PocketCasts("a@b.c", "pw", http=fake, ttl=90, now=lambda: t[0])
snap = c.snapshot()
check("played episodes are left out", [e["id"] for e in snap["inProgress"]] == ["e1", "e3"])
e1 = snap["inProgress"][0]
check("in progress fields", e1["title"] == "Ep one" and e1["show"] == "Show One" and e1["pos"] == 1200 and e1["dur"] == 3600 and e1["art"].endswith("/280/p1.jpg"))
check("null duration/position become 0", snap["inProgress"][1]["pos"] == 0 and snap["inProgress"][1]["dur"] == 0)
check("up next from a uuid-keyed map, with show name", snap["upNext"][0] == {"id": "n1", "title": "Next one", "show": "Show Two", "art": pc.ART % "p2"})
check("up next entry without a title is looked up", snap["upNext"][1]["title"] == "Looked up" and snap["upNext"][1]["show"] == "Show One")
c2 = pc.PocketCasts("a@b.c", "pw", http=lambda m, u, h, b: fake(m, u, h, b) if not u.endswith("/up_next/list") else (200, {"episodes": [{"uuid": "e1", "title": "Ep one", "podcast": "p1"}, {"uuid": "n1", "title": "Next one", "podcast": "p2"}]}))
state["logins"] = 0; s2 = c2.snapshot()
check("an episode already in progress is not repeated in Up Next", [e["id"] for e in s2["upNext"]] == ["n1"])
state["logins"] = 0
n = len(calls); c.snapshot(); check("cached for 90 s (no new calls)", len(calls) == n)
t[0] += 100; state["expire"] = True; logins = state["logins"]; snap2 = c.snapshot()
check("expired token: logs in again once and carries on", state["logins"] == logins + 1 and snap2["inProgress"][0]["id"] == "e1" and "error" not in snap2)
t[0] += 100; state["fail"] = True; snap3 = c.snapshot()
check("service down: previous data returned with an error note", snap3["inProgress"][0]["id"] == "e1" and "error" in snap3)
check("not configured", not pc.PocketCasts("", "").configured())
try: pc.PocketCasts("", "").snapshot(); check("raises", False)
except pc.NotConfigured: check("raises NotConfigured", True)

class Stub: name = "stub"; transcribe = lambda self, p: ""
d = tempfile.mkdtemp(); db = d + "/i.db"
x = sqlite3.connect(db); x.execute("create table whatsapp_inbox(id text primary key, body text not null, sent_at text not null, received_at text not null, state text not null default 'new')"); x.commit()
def serve(client):
    srv = s.make_server("t" * 20, Stub(), db, "127.0.0.1", 0, log=lambda *a: None, pocketcasts=client)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv.server_address[1]
def get(port, path, tok="t" * 20):
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers={"X-Token": tok})
    try:
        with urllib.request.urlopen(r) as y: return y.status, json.loads(y.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
state.update(fail=False, logins=0); good = pc.PocketCasts("a@b.c", "pw", http=fake)
p = serve(good)
code, body = get(p, "/podcasts"); check("endpoint returns the snapshot", code == 200 and body["inProgress"][0]["title"] == "Ep one")
check("endpoint needs the token", get(p, "/podcasts", tok="x")[0] == 401)
check("404 when not configured", get(serve(pc.PocketCasts("", "")), "/podcasts")[0] == 404 and get(serve(None), "/podcasts")[0] == 404)
bad = pc.PocketCasts("a@b.c", "pw", http=lambda *a: (500, None))
check("502 when Pocket Casts is down and nothing cached", get(serve(bad), "/podcasts")[0] == 502)
check("health still works", get(p, "/health")[0] == 200)
print("pocketcasts tests ok:", ok)
