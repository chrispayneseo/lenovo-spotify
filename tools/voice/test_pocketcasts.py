import json, os, sys, threading, urllib.request, urllib.error, tempfile, sqlite3
sys.path.insert(0, os.path.dirname(__file__))
import pocketcasts_client as pc, clock_voice_service as s

ok = 0
def check(name, cond):
    global ok
    assert cond, name; ok += 1

calls = []; writes = []; state = {"logins": 0, "expire": False, "fail": False}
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
    if path == "/user/episode": return 200, {"title": "Looked up", "podcastUuid": "p1", "url": "https://cdn.example/ep.mp3"}
    if path == "/user/history": return (500, None) if state.get("noHistory") else (200, {"episodes": state.get("history", [])})
    if path == "/user/new_releases": return (500, None) if state.get("noNew") else (200, {"episodes": state.get("newrel", [])})
    if path in ("/sync/update_episode", "/up_next/remove"): writes.append((path, json.loads(body))); return 200, {}
    return 404, None

t = [1000.0]
c = pc.PocketCasts("a@b.c", "pw", http=fake, ttl=90, now=lambda: t[0])
snap = c.snapshot()
check("played episodes are left out", [e["id"] for e in snap["inProgress"]] == ["e1", "e3"])
e1 = snap["inProgress"][0]
check("in progress fields", e1["title"] == "Ep one" and e1["show"] == "Show One" and e1["pos"] == 1200 and e1["dur"] == 3600 and e1["art"].endswith("/280/p1.jpg"))
check("null duration/position become 0", snap["inProgress"][1]["pos"] == 0 and snap["inProgress"][1]["dur"] == 0)
check("up next from a uuid-keyed map, with show name", snap["upNext"][0] == {"id": "n1", "title": "Next one", "show": "Show Two", "art": pc.ART % "p2", "podcast": "p2", "url": ""})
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


# ---- latest played, and new releases (Podcasts page) ----
import datetime
NOW = 1700000000
iso = lambda x: datetime.datetime.fromtimestamp(x, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def fresh(**kw):
    state.update(logins=0, fail=False, expire=False, noHistory=False, noNew=False, history=[], newrel=[]); state.update(kw)
    return pc.PocketCasts("a@b.c", "pw", http=fake, now=lambda: NOW)
sn = fresh(history=[{"uuid": "h1", "title": "Heard last", "podcastUuid": "p1", "duration": 100, "playedUpTo": 100, "playingStatus": 3}]).snapshot()
check("latest is the first history item, marked finished when played", sn["latest"]["id"] == "h1" and sn["latest"]["title"] == "Heard last" and sn["latest"]["show"] == "Show One" and sn["latest"]["finished"] is True and sn["latest"]["pos"] == 100 and sn["latest"]["dur"] == 100 and sn["latest"]["art"].endswith("/280/p1.jpg"))
sn = fresh(history=[{"uuid": "h2", "title": "Half way", "podcastUuid": "p2", "duration": 200, "playedUpTo": 50, "playingStatus": 2}]).snapshot()
check("an unfinished latest episode is not marked finished", sn["latest"]["finished"] is False and sn["latest"]["pos"] == 50)
sn = fresh(noHistory=True).snapshot()
check("history route failing: falls back to the newest in-progress episode", sn["latest"]["id"] == "e1" and sn["latest"]["finished"] is False)
empty = lambda m, u, h, b: (200, {"episodes": []}) if u.endswith(("/user/in_progress", "/user/history")) else fake(m, u, h, b)
state.update(logins=0, noHistory=False); sn = pc.PocketCasts("a@b.c", "pw", http=empty, now=lambda: NOW).snapshot()
check("nothing played at all: latest is None", sn["latest"] is None)
rel = lambda eid, pub, podcast="p1", status=0: {"uuid": eid, "title": "T " + eid, "podcastUuid": podcast, "published": pub, "duration": 1800, "playingStatus": status}
sn = fresh(newrel=[rel("n_bad", "soon"), rel("n_old", NOW - 86400 * 20), rel("n2", NOW - 86400 * 3, "p2"), rel("n_played", NOW - 100, status=3), rel("n1", iso(NOW - 3600))]).snapshot()
check("new: only the last 14 days and unplayed, newest first, unparsable date kept last", [e["id"] for e in sn["new"]] == ["n1", "n2", "n_bad"])
check("new: published in epoch seconds (ISO strings parsed), 0 when unparsable", sn["new"][0]["published"] == NOW - 3600 and sn["new"][1]["published"] == NOW - 86400 * 3 and sn["new"][2]["published"] == 0)
check("new: show name, cover and length filled in", sn["new"][1]["show"] == "Show Two" and sn["new"][1]["art"].endswith("/280/p2.jpg") and sn["new"][1]["dur"] == 1800 and sn["new"][1]["title"] == "T n2" and sn["newError"] is None)
sn = fresh(newrel=[rel("m%d" % i, NOW - 60 * i) for i in range(15)]).snapshot()
check("new: at most 12 kept", len(sn["new"]) == 12 and sn["new"][0]["id"] == "m0")
sn = fresh(noNew=True).snapshot()
check("new-releases route failing: new is None (not []), newError says why, the rest still works", sn["new"] is None and sn["newError"] and sn["inProgress"][0]["id"] == "e1")
sn = fresh().snapshot()
check("no new releases: an empty list, not None", sn["new"] == [] and sn["newError"] is None)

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
n0 = len(calls); get(p, "/podcasts"); cached_calls = len(calls) - n0; get(p, "/podcasts?fresh=1")
check("?fresh=1 skips the cache, a plain request does not", cached_calls == 0 and len(calls) - n0 > 0 and get(p, "/podcasts?fresh=1")[0] == 200)
check("health still works", get(p, "/health")[0] == 200)
# ---- player support: stream url, saving position, marking played ----
U1, U2 = "0123abcd-1111-2222-3333-444455556666", "89ab0000-1111-2222-3333-444455556666"
state.update(fail=False, logins=0, expire=False)
w = pc.PocketCasts("a@b.c", "pw", http=fake)
check("episode url lookup", w.episode_url(U1) == {"url": "https://cdn.example/ep.mp3", "podcast": "p1"})
try: w.episode_url("x; drop"); check("bad id refused", False)
except ValueError: check("bad episode id refused", True)
del writes[:]
check("progress is written as status 2 with the position as text", w.progress(U2, U1, 754) and writes[-1] == ("/sync/update_episode", {"uuid": U1, "podcast": U2, "status": 2, "position": "754"}))
check("negative or silly positions are clamped", w.progress(U2, U1, -5) and writes[-1][1]["position"] == "0" and w.progress(U2, U1, 10**9) and writes[-1][1]["position"] == "86400")
del writes[:]
check("finished: marked played (3) and removed from Up Next", w.finished(U2, U1) and writes[0][1]["status"] == 3 and writes[1] == ("/up_next/remove", {"version": 2, "uuids": [U1]}))
try: w.progress("bad id!", U1, 1); check("bad podcast id refused", False)
except ValueError: check("bad podcast id refused", True)
ro = pc.PocketCasts("a@b.c", "pw", http=fake, write=False); del writes[:]
check("write switched off: nothing is sent", ro.progress(U2, U1, 5) is False and ro.finished(U2, U1) is False and not writes)
check("snapshot carries url and podcast for playback", snap["inProgress"][0]["podcast"] == "p1" and "url" in snap["inProgress"][0] and "queue" in snap and len(snap["queue"]) >= 1)

def post(port, path, obj, tok="t" * 20):
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=json.dumps(obj).encode(), method="POST", headers={"X-Token": tok})
    try:
        with urllib.request.urlopen(r) as y: return y.status, json.loads(y.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
del writes[:]; pp = serve(pc.PocketCasts("a@b.c", "pw", http=fake))
check("endpoint /podcasts/progress", post(pp, "/podcasts/progress", {"podcast": U2, "episode": U1, "position": 120}) == (200, {"ok": True, "written": True}) and writes[-1][1]["position"] == "120")
check("endpoint /podcasts/done", post(pp, "/podcasts/done", {"podcast": U2, "episode": U1})[0] == 200 and writes[-1][0] == "/up_next/remove")
check("endpoint refuses bad ids and bad tokens", post(pp, "/podcasts/progress", {"podcast": "x y", "episode": U1, "position": 1})[0] == 400 and post(pp, "/podcasts/done", {"podcast": U2, "episode": U1}, tok="x")[0] == 401)
check("endpoint /podcasts/url", get(pp, "/podcasts/url?uuid=" + U1) == (200, {"url": "https://cdn.example/ep.mp3", "podcast": "p1"}) and get(pp, "/podcasts/url?uuid=bad%20id")[0] == 400)
check("write endpoints 404 when not set up", post(serve(pc.PocketCasts("", "")), "/podcasts/done", {"podcast": U2, "episode": U1})[0] == 404)
print("pocketcasts tests ok:", ok)
