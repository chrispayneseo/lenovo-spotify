#!/usr/bin/env python3
"""Checks the extended-permission login of scripts/spotify_probe.py with the network, browser and clock stubbed out.
    python3 scripts/test_spotify_probe.py"""
import contextlib, importlib.util, io, json, os, stat, sys, tempfile, urllib.parse

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("probe", os.path.join(here, "spotify_probe.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
ok = 0
def check(name, cond):
    global ok
    assert cond, name; ok += 1

TOKEN = "R" * 40
def run(argv):
    tmp = tempfile.mkdtemp(); m.CONF = tmp; m.TOKEN_FILE = os.path.join(tmp, "tokens.json"); m.CLIENT_FILE = os.path.join(tmp, "client_id")
    seen = {}
    m.client_id = lambda: "cid"
    m.webbrowser.open = lambda url: seen.setdefault("url", url)
    m.wait_for_code = lambda state: "code123"
    m.post_form = lambda url, data: {"access_token": "ACCESS-TOKEN-XYZ", "refresh_token": TOKEN, "expires_in": 3600}
    buf = io.StringIO(); sys.argv = ["spotify_probe.py"] + argv
    with contextlib.redirect_stdout(buf): m.main()
    scopes = urllib.parse.parse_qs(urllib.parse.urlparse(seen["url"]).query)["scope"][0].split()
    return tmp, scopes, buf.getvalue()

tmp, scopes, out = run(["login", "--start-scopes"])
check("the three history/playlist permissions are requested", {"user-read-recently-played", "playlist-read-private", "playlist-read-collaborative"} <= set(scopes))
check("the existing playback permissions are still requested", {"user-read-playback-state", "user-modify-playback-state", "user-read-currently-playing"} <= set(scopes))
f = os.path.join(tmp, "sptoken.json")
check("the clock's token file is written", json.load(open(f)) == {"refresh_token": TOKEN})
check("only its owner can read it (mode 600)", stat.S_IMODE(os.stat(f).st_mode) == 0o600)
check("neither token is ever printed", TOKEN not in out and "ACCESS-TOKEN-XYZ" not in out)
check("the probe's own tokens.json is left alone", not os.path.exists(os.path.join(tmp, "tokens.json")))
tmp, scopes, out = run(["login"])
check("a plain login asks for the old three permissions only", set(scopes) == {"user-read-playback-state", "user-modify-playback-state", "user-read-currently-playing"})
check("a plain login saves tokens.json as before and no clock file", os.path.exists(os.path.join(tmp, "tokens.json")) and not os.path.exists(os.path.join(tmp, "sptoken.json")))
print("spotify_probe tests ok: %d" % ok)
