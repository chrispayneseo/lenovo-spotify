import json, os, sys, threading, urllib.request, tempfile, sqlite3
sys.path.insert(0, os.path.dirname(__file__))
import phonewatch as pw, pocketcasts_client as pc, clock_voice_service as s

ok = 0
def check(name, cond):
    global ok
    assert cond, name; ok += 1

# ---- text from show notes ----
t = pw.html_to_text("<p>Hello &amp; welcome to <b>the show</b>.</p><p>Today:<br>one&nbsp;two</p><ul><li>First</li><li>Second</li></ul><script>x()</script>")
check("html becomes readable text", t == "Hello & welcome to the show.\nToday:\none two\n• First\n• Second", )
check("long notes are cut at a word with an ellipsis", pw.html_to_text("word " * 600, 100).endswith("…") and len(pw.html_to_text("word " * 600, 100)) <= 101)
check("empty notes", pw.html_to_text(None) == "")

# ---- the activity rules, with a fake client and a fake clock ----
now = [1000.0]; logs = []; heads = [None]; notes_calls = []
class FakeClient:
    def phone_head(self): return heads[0]
def H(id, pos=0, title=None): return {"id": id, "title": title or "Ep " + id, "podcast": "pod" + id, "show": "Show", "art": "https://x/" + id + ".jpg", "pos": pos, "dur": 3000}
def notes(p, e): notes_calls.append(e); return "About " + e
w = pw.PhoneWatch(FakeClient(), now=lambda: now[0], hold=300, idle=60, active=15, log=logs.append, notes=notes)
def poll(dt=15, head="keep"):
    now[0] += dt
    if head != "keep": heads[0] = head
    w.poll()

heads[0] = H("a", 100); poll(0)
check("first look only sets the baseline: nothing playing", w.view() == {"active": False})
poll(60); check("nothing changes: still quiet", not w.view()["active"])
poll(60, H("b", 0)); v = w.view()
check("top of Up Next changed: playing, with title, show, art, description", v["active"] and v["title"] == "Ep b" and v["show"] == "Show" and v["desc"] == "About b" and v["art"].endswith("b.jpg"))
check("log says what started it", any("top of Up Next changed" in l for l in logs))
poll(15, H("b", 60)); check("position moves: counts as listening (still active)", w.view()["active"] and any("still listening" in l for l in logs))
now[0] += 290; w.poll(); check("no change for 290 s: still within the 300 s hold", w.view()["active"])
now[0] += 20; w.poll(); check("quiet for over 300 s: hidden", not w.view()["active"] and any("quiet" in l for l in logs))
poll(15, H("b", 61)); check("a position nudge of 1 s does not wake it", not w.view()["active"])
poll(15, H("b", 400)); check("a big jump in position wakes it (seek / resumed)", w.view()["active"])
heads[0] = None; poll(15); check("empty Up Next: not active", not w.view()["active"])
poll(15, H("c", 0)); check("something new at the top after an empty queue: active", w.view()["active"] and w.view()["id"] == "c")
check("show notes fetched once per episode", notes_calls.count("c") == 1 and (poll(15, H("c", 30)) or notes_calls.count("c") == 1))

# ---- the clock's own playback is not mirrored back ----
w2 = pw.PhoneWatch(FakeClient(), now=lambda: now[0], hold=300, log=lambda m: None, notes=notes)
heads[0] = H("a", 100); w2.poll()
w2.own_write(); now[0] += 15; heads[0] = H("a", 400); w2.poll()
check("position written by the clock itself is ignored", not w2.view()["active"])
now[0] += 15; heads[0] = H("a", 430); w2.poll()
check("...and is still ignored inside the 2 minute window", not w2.view()["active"])
now[0] += 130; heads[0] = H("a", 700); w2.poll()
check("after the window a real jump counts again", w2.view()["active"] is True)

# ---- description failure is not fatal ----
def bad(p, e): raise RuntimeError("down")
w3 = pw.PhoneWatch(FakeClient(), now=lambda: now[0], hold=300, log=lambda m: None, notes=bad)
heads[0] = H("a", 1); w3.poll(); now[0] += 15; heads[0] = H("z", 0); w3.poll()
check("no description: still active, empty text", w3.view()["active"] and w3.view()["desc"] == "")

# ---- the real client: phone_head with the Pocket Casts calls stubbed ----
calls = []
def fake(method, url, headers, body):
    path = url.replace(pc.API, ""); calls.append(path)
    if path == "/user/login": return 200, {"token": "t"}
    if path == "/up_next/list": return 200, {"episodes": {"e9": {"title": "Top one", "podcast": "p9"}, "e8": {"title": "Second", "podcast": "p8"}}}
    if path == "/user/in_progress": return 200, {"episodes": [{"uuid": "e9", "playedUpTo": 321, "duration": 2000}]}
    if path == "/user/podcast/list": return 200, {"podcasts": [{"uuid": "p9", "title": "Nine Show"}]}
    return 404, None
c = pc.PocketCasts("a@b.c", "pw", http=fake)
hd = c.phone_head()
check("phone_head: first of Up Next with its position and show name", hd == {"id": "e9", "title": "Top one", "podcast": "p9", "show": "Nine Show", "art": pc.ART % "p9", "pos": 321, "dur": 2000})
n = len(calls); c.phone_head(); check("show names cached between looks (2 calls per look)", len(calls) - n == 2)

# ---- the endpoint ----
class Stub: name = "stub"; transcribe = lambda self, p: ""
d = tempfile.mkdtemp(); db = d + "/i.db"
x = sqlite3.connect(db); x.execute("create table whatsapp_inbox(id text primary key, body text not null, sent_at text not null, received_at text not null, state text not null default 'new')"); x.commit()
def serve(watch, client=None):
    srv = s.make_server("t" * 20, Stub(), db, "127.0.0.1", 0, log=lambda *a: None, pocketcasts=client, watch=watch)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv.server_address[1]
def get(port, path, tok="t" * 20):
    import urllib.error
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers={"X-Token": tok})
    try:
        with urllib.request.urlopen(r) as y: return y.status, json.loads(y.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
p = serve(w)
code, body = get(p, "/podcasts/now"); check("endpoint returns the watcher's view", code == 200 and body["active"] and body["id"] == "c")
check("endpoint needs the token", get(p, "/podcasts/now", tok="x")[0] == 401)
check("404 when watching is off", get(serve(None), "/podcasts/now")[0] == 404)
print("phonewatch tests ok:", ok)
