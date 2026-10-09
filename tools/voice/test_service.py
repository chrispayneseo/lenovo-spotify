import io, json, os, sqlite3, struct, tempfile, threading, urllib.request, urllib.error, wave, sys
sys.path.insert(0, os.path.dirname(__file__))
import clock_voice_service as s

class Stub:
    name = "stub"
    def __init__(self): self.got = None
    def transcribe(self, pcm): self.got = len(pcm); return "buy milk tomorrow"

d = tempfile.mkdtemp(); db = os.path.join(d, "i.sqlite3")
c = sqlite3.connect(db); c.execute("CREATE TABLE whatsapp_inbox (id TEXT PRIMARY KEY, body TEXT NOT NULL, sent_at TEXT NOT NULL, received_at TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'new', created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))"); c.commit(); c.close()
st = Stub(); srv = s.make_server("t" * 20, st, db, "127.0.0.1", 0, log=lambda *a: None)
port = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()

def call(path, data=None, tok="t" * 20):
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, method="POST" if data is not None else "GET", headers={"X-Token": tok})
    try:
        with urllib.request.urlopen(r) as x: return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

def wav(n=16000, rate=16000, ch=1):
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(ch); w.setsampwidth(2); w.setframerate(rate); w.writeframes(b"\x01\x00" * n * ch); w.close(); return b.getvalue()

ok = 0
def check(name, cond):
    global ok
    assert cond, name; ok += 1
check("health", call("/health")[0] == 200)
check("bad token", call("/health", tok="x")[0] == 401 and call("/transcribe", wav(), tok="x")[0] == 401)
import http.client
def raw_get(path, tok):                      # http.client lets us send a non-ASCII header value (urllib would refuse)
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5); c.putrequest("GET", path); c.putheader("X-Token", tok); c.endheaders(); r = c.getresponse(); return r.status
check("non-ASCII token is a clean 401, not a dropped connection", raw_get("/health", "caf\xe9") == 401)
code, r = call("/transcribe", wav()); check("transcribe", code == 200 and r["text"] == "buy milk tomorrow" and st.got == 32000)
check("wrong rate", call("/transcribe", wav(rate=8000))[0] == 400)
check("stereo", call("/transcribe", wav(ch=2))[0] == 400)
check("garbage", call("/transcribe", b"not a wav")[0] == 400)
try:
    big = call("/transcribe", b"x" * (s.MAX_AUDIO + 1))[0] == 413
except (urllib.error.URLError, ConnectionError):
    big = True            # the server answered 413 and closed before the client finished sending: also a refusal
check("too big", big)
check("empty text", call("/send", json.dumps({"text": "  "}).encode())[0] == 400)
check("send", call("/send", json.dumps({"text": "buy milk tomorrow"}).encode())[0] == 200)
row = sqlite3.connect(db).execute("SELECT id, body, state FROM whatsapp_inbox").fetchall()
check("row", len(row) == 1 and row[0][0].startswith("clock.") and row[0][1] == "[from the clock] buy milk tomorrow" and row[0][2] == "new")
check("no audio files", os.listdir(d) == ["i.sqlite3"])
check("peer rule", s.private_peer("192.168.0.9") and s.private_peer("127.0.0.1") and not s.private_peer("8.8.8.8"))
check("unknown path", call("/nope", b"{}")[0] == 404)
print("service tests ok:", ok)
