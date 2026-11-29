#!/usr/bin/env python3
"""Spotify Web API probe for the clock display project (stdlib only; runs on the Dell/Mac, NOT on the clock).

  python3 scripts/spotify_probe.py login                 one-time browser login (PKCE, no client secret)
  python3 scripts/spotify_probe.py login --start-scopes  login for "Start Spotify from the clock": also asks for the recently-played and
                                                         playlist permissions and writes ~/work/spotify/sptoken.json (mode 600, just the new
                                                         refresh token) for the adb step in OPERATIONS.md; tokens.json is left alone
  python3 scripts/spotify_probe.py probe                 READ-ONLY calls: /me, player state, devices, currently-playing
  python3 scripts/spotify_probe.py probe --writes        + same-value volume set and same-device transfer (asks 'yes' each)
  python3 scripts/spotify_probe.py probe --transport     + pause then resume (asks 'yes')
  python3 scripts/spotify_probe.py probe --skip          + next then previous track (asks 'yes')

Setup: see SPOTIFY-SETUP.md. Client ID is read from $SPOTIFY_CLIENT_ID or ~/work/spotify/client_id.
Tokens are saved to ~/work/spotify/tokens.json (chmod 600, outside the repo). Results go to logs/spotify-probe.txt (git-ignored).
Purpose: learn which player endpoints work for a development-mode app after Spotify's Feb-2026 changes, before building the clock UI.
"""
import argparse, base64, hashlib, http.server, json, os, secrets, sys, time
import urllib.error, urllib.parse, urllib.request, webbrowser

CONF = os.path.expanduser("~/work/spotify")
CLIENT_FILE = os.path.join(CONF, "client_id")
TOKEN_FILE = os.path.join(CONF, "tokens.json")
PORT = 8888
REDIRECT = "http://127.0.0.1:%d/callback" % PORT
SCOPES = "user-read-playback-state user-modify-playback-state user-read-currently-playing"
START_SCOPES = SCOPES + " user-read-recently-played playlist-read-private playlist-read-collaborative"      # the clock's idle Play page (recent tiles, playlist names)
CLOCK_TOKEN_FILE = "sptoken.json"
AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "spotify-probe.txt")


def b64url(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def pkce_challenge(verifier):
    return b64url(hashlib.sha256(verifier.encode()).digest())


def client_id():
    cid = os.environ.get("SPOTIFY_CLIENT_ID") or (open(CLIENT_FILE).read().strip() if os.path.exists(CLIENT_FILE) else "")
    if not cid:
        sys.exit("No client id. Put it in %s (see SPOTIFY-SETUP.md)" % CLIENT_FILE)
    return cid


def post_form(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        sys.exit("token endpoint error %s: %s" % (e.code, e.read().decode()[:200]))


def save_tokens(tok, old_refresh=None):
    tok = dict(tok)
    tok["expires_at"] = time.time() + tok.get("expires_in", 3600) - 30
    tok.setdefault("refresh_token", old_refresh)
    os.makedirs(CONF, exist_ok=True)
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(tok, f)


def wait_for_code(expected_state, port=PORT, timeout=300):
    """Serve one loopback request on 127.0.0.1:port and return the authorisation code."""
    result = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result["q"] = {k: v[0] for k, v in q.items()}
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Login received. You can close this tab and return to the terminal.")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    srv.timeout = timeout
    srv.handle_request()
    srv.server_close()
    q = result.get("q")
    if not q:
        sys.exit("timed out waiting for the browser")
    if q.get("state") != expected_state:
        sys.exit("state mismatch; aborting")
    if "error" in q:
        sys.exit("authorisation error: %s" % q["error"])
    return q["code"]


def write_clock_token(tok):
    """Just the refresh token, for `adb push` to the clock (SpotifyReceiver). Mode 600; the token is never printed."""
    rt = tok.get("refresh_token")
    if not rt:
        sys.exit("Spotify did not return a refresh token; nothing written.")
    path = os.path.join(CONF, CLOCK_TOKEN_FILE)
    os.makedirs(CONF, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"refresh_token": rt}, f)
    return path


def login(start_scopes=False):
    cid = client_id()
    verifier = secrets.token_urlsafe(64)
    state = secrets.token_urlsafe(16)
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": cid, "scope": START_SCOPES if start_scopes else SCOPES, "redirect_uri": REDIRECT,
        "state": state, "code_challenge_method": "S256", "code_challenge": pkce_challenge(verifier)})
    print("Open this URL in your browser if it does not open by itself:\n" + url + "\n")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    code = wait_for_code(state)
    tok = post_form(TOKEN_URL, {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
                                "client_id": cid, "code_verifier": verifier})
    if start_scopes:
        print("Logged in; the clock's token is in", write_clock_token(tok), "(mode 600; never commit or paste it; see OPERATIONS.md, Start Spotify from the clock)")
        return
    save_tokens(tok)
    print("Logged in; tokens saved to", TOKEN_FILE, "(never commit or paste this file)")


def access_token():
    if not os.path.exists(TOKEN_FILE):
        sys.exit("Not logged in. Run: python3 scripts/spotify_probe.py login")
    tok = json.load(open(TOKEN_FILE))
    if time.time() >= tok.get("expires_at", 0):
        new = post_form(TOKEN_URL, {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": client_id()})
        save_tokens(new, old_refresh=tok["refresh_token"])
        tok = json.load(open(TOKEN_FILE))
    return tok["access_token"]


def api(method, path, params=None, body=None):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = json.dumps(body).encode() if body is not None else (b"" if method in ("PUT", "POST") else None)
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + access_token(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw.strip() else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            j = json.loads(raw)
        except Exception:
            j = {"raw": raw[:150]}
        return e.code, j


def note(results, name, status, detail=""):
    line = "%-34s %s  %s" % (name, status, detail)
    print(line)
    results.append(line)


def errmsg(j):
    if isinstance(j, dict):
        e = j.get("error")
        if isinstance(e, dict):
            return str(e.get("message", ""))[:110]
        return str(e or j.get("raw", ""))[:110]
    return ""


def confirm(text):
    return input("  %s\n  Type exactly 'yes' to run it: " % text).strip() == "yes"


def probe(args):
    results = []
    print("== READ-ONLY calls")
    s, j = api("GET", "/me")
    note(results, "GET /me", s, ("product=%s" % j.get("product")) if s == 200 else errmsg(j))
    s, j = api("GET", "/me/player")
    dev = None
    if s == 200 and j:
        dev = j.get("device") or {}
        note(results, "GET /me/player", s, "is_playing=%s device=%s(%s) volume=%s" % (
            j.get("is_playing"), dev.get("name"), dev.get("type"), dev.get("volume_percent")))
    else:
        note(results, "GET /me/player", s, "no active playback (204) or error: " + errmsg(j))
    s, j = api("GET", "/me/player/devices")
    devs = (j or {}).get("devices", []) if s == 200 else []
    note(results, "GET /me/player/devices", s, "%d device(s): %s" % (len(devs), ", ".join("%s(%s)" % (d.get("name"), d.get("type")) for d in devs)) if s == 200 else errmsg(j))
    s, j = api("GET", "/me/player/currently-playing")
    note(results, "GET /me/player/currently-playing", s, ("item present" if (j and j.get("item")) else "nothing playing") if s in (200, 204) else errmsg(j))

    if args.writes or args.transport or args.skip:
        if not dev or not dev.get("id"):
            print("\nNo active device: start playing something in Spotify first, then rerun with the write flags.")
        else:
            print("\n== WRITE calls (your Spotify playback, not the clock)")
    if (args.writes) and dev and dev.get("id"):
        vol = dev.get("volume_percent")
        if vol is not None and confirm("PUT /me/player/volume?volume_percent=%s  (same value as now: no audible change)" % vol):
            s, j = api("PUT", "/me/player/volume", {"volume_percent": vol})
            note(results, "PUT /me/player/volume", s, errmsg(j))
        if confirm("PUT /me/player  transfer to the SAME active device, play=false (no change intended)"):
            s, j = api("PUT", "/me/player", body={"device_ids": [dev["id"]], "play": False})
            note(results, "PUT /me/player (transfer)", s, errmsg(j))
    if args.transport and dev and dev.get("id"):
        if confirm("PUT /me/player/pause then PUT /me/player/play (resume) on the active device"):
            s, j = api("PUT", "/me/player/pause")
            note(results, "PUT /me/player/pause", s, errmsg(j))
            time.sleep(1.5)
            s, j = api("PUT", "/me/player/play")
            note(results, "PUT /me/player/play", s, errmsg(j))
    if args.skip and dev and dev.get("id"):
        if confirm("POST /me/player/next then POST /me/player/previous (will briefly change track)"):
            s, j = api("POST", "/me/player/next")
            note(results, "POST /me/player/next", s, errmsg(j))
            time.sleep(1.5)
            s, j = api("POST", "/me/player/previous")
            note(results, "POST /me/player/previous", s, errmsg(j))
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write("== probe %s\n" % time.strftime("%Y-%m-%dT%H:%M:%S"))
        f.write("\n".join(results) + "\n")
    print("\nSaved summary to logs/spotify-probe.txt (local only). Statuses: 2xx works, 403 restricted/not allowed, 404 no device.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login").add_argument("--start-scopes", action="store_true")
    p = sub.add_parser("probe")
    p.add_argument("--writes", action="store_true")
    p.add_argument("--transport", action="store_true")
    p.add_argument("--skip", action="store_true")
    args = ap.parse_args()
    login(args.start_scopes) if args.cmd == "login" else probe(args)


if __name__ == "__main__":
    main()
