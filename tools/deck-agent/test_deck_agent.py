import http.server, json, os, stat, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dock, deck_agent as da

ok = 0
def check(name, cond):
    global ok
    assert cond, name; ok += 1

PORTS = """Hardware Port: Ethernet Adapter (en4)
Device: en4
Ethernet Address: aa:bb:cc:00:00:01

Hardware Port: Wi-Fi
Device: en0
Ethernet Address: aa:bb:cc:00:00:02

Hardware Port: Thunderbolt Bridge
Device: bridge0
Ethernet Address: N/A

Hardware Port: USB 10/100/1G/2.5G LAN
Device: en7
Ethernet Address: aa:bb:cc:00:00:03

Hardware Port: iPhone USB
Device: en9
Ethernet Address: aa:bb:cc:00:00:04
"""
UP = "en7: flags=8863<UP>\n\tether aa:bb:cc:00:00:03\n\tmedia: autoselect (1000baseT <full-duplex>)\n\tinet 192.168.0.40 netmask 0xffffff00 broadcast 192.168.0.255\n\tstatus: active\n"
DOWN = "en7: flags=8822<BROADCAST>\n\tether aa:bb:cc:00:00:03\n\tstatus: inactive\n"
NOIP = "en7: flags=8863<UP>\n\tether aa:bb:cc:00:00:03\n\tmedia: autoselect (1000baseT <full-duplex>)\n\tstatus: active\n"
LINKLOCAL = "en7: flags=8863<UP>\n\tmedia: autoselect (1000baseT <full-duplex>)\n\tinet 169.254.12.3 netmask 0xffff0000\n\tstatus: active\n"

# ---- dock detection ----
check("Wi-Fi, bridge and iPhone ports are excluded by name", dock.wired_devices(PORTS) == ["en4", "en7"])
check("Wi-Fi, bridge, iPhone USB ignored", "en0" not in dock.wired_devices(PORTS) and "bridge0" not in dock.wired_devices(PORTS) and "en9" not in dock.wired_devices(PORTS))
check("active link with an IP is up", dock.link_up(UP))
check("inactive link is down", not dock.link_up(DOWN))
check("active but no address is down", not dock.link_up(NOIP))
check("link-local address is down", not dock.link_up(LINKLOCAL))
def fake(up_dev):
    def run(argv):
        if argv[0] == "networksetup": return PORTS
        return UP if argv[1] == up_dev else DOWN
    return run
check("docked when a wired port is up", dock.raw_docked(fake("en7")))
check("not docked when all wired ports are down", not dock.raw_docked(fake("none")))
def boom(argv): raise OSError("no tool")
check("tool failure means not docked", not dock.raw_docked(boom))

ds = dock.DockState(hold=3)
check("starts undocked", not ds.docked and ds.since is None)
check("a first docked reading does not commit yet", not ds.update(True, 100) and not ds.docked)
check("a wiggle (back to undocked) cancels it", not ds.update(False, 101) and not ds.docked)
ds.update(True, 110); check("2 s of docked: still not committed", not ds.update(True, 112) and not ds.docked)
check("3 s of docked: committed, since set", ds.update(True, 113) and ds.docked and ds.since == 113)
ds.update(False, 200); check("unplug is also debounced", ds.docked)
check("unplug commits after 3 s", ds.update(False, 203) and not ds.docked and ds.since is None)
d2 = dock.DockState(); d2.start(True, 50); check("start() takes the first reading directly", d2.docked and d2.since == 50)

# real output from Chris's MacBook Air (adapter named after its chip, Wi-Fi also active)
REAL_PORTS = """Hardware Port: Ethernet Adapter (en2)
Device: en2
Ethernet Address: 8e:58:06:2c:e3:cc

Hardware Port: AX88179A
Device: en5
Ethernet Address: a0:ce:c8:ad:ea:51

Hardware Port: Thunderbolt Bridge
Device: bridge0
Ethernet Address: 36:5d:b9:66:ad:80

Hardware Port: Wi-Fi
Device: en0
Ethernet Address: fc:b2:14:7b:71:e1

Hardware Port: Thunderbolt 1
Device: en1
Ethernet Address: 36:5d:b9:66:ad:80
"""
IF = {"en2": "en2: flags=8863<UP>\n\tmedia: none\n\tstatus: inactive\n",
      "en1": "en1: flags=8963<UP>\n\tmedia: autoselect <full-duplex>\n\tstatus: inactive\n",
      "en0": "en0: flags=8863<UP>\n\tmedia: autoselect\n\tinet 192.168.0.119 netmask 0xffffff00\n\tstatus: active\n",
      "en5": "en5: flags=8863<UP>\n\tmedia: autoselect (1000baseT <full-duplex>)\n\tinet 192.168.0.161 netmask 0xffffff00\n\tstatus: active\n"}
def real(unplugged=False):
    def run(argv):
        if argv[0] == "networksetup": return REAL_PORTS
        if argv[1] == "en5" and unplugged: return "en5: flags=8822\n\tmedia: autoselect (none)\n\tstatus: inactive\n"
        return IF[argv[1]]
    return run
check("chip-named USB adapter (AX88179A) with cable in counts as docked", dock.raw_docked(real()))
check("same Mac with the cable out is not docked (Wi-Fi alone does not count)", not dock.raw_docked(real(unplugged=True)))
check("Wi-Fi with an IP is never mistaken for Ethernet", not dock.link_up(IF["en0"]))

# ---- signing and command checks ----
SECRET = "s" * 40
cfg = {"mac": "personal", "topic_prefix": "pfx", "secret": SECRET, "ntfy_base": "http://x",
       "actions": ["open_spotify", "open_website", "mic_toggle", "open_alfred", "open_claude_new"],
       "sites": {"site1": "https://example.com/a", "bad": "http://nope"}, "alfred_bundle_id": "com.google.Chrome.app.abc"}
def cmd(action="open_spotify", ts=None, mid="m1", arg=None, secret=SECRET):
    return da.signed(secret, {"type": "cmd", "v": 1, "id": mid, "action": action, "arg": arg, "ts": int(ts if ts is not None else time.time())})
now = time.time()
check("good command accepted", da.check_command(cfg, cmd(), now, da.Replay()) == (True, None))
check("wrong secret rejected", da.check_command(cfg, cmd(secret="t" * 40), now, da.Replay())[1] == "bad signature")
m = cmd(); m["action"] = "open_terminal"
check("tampered action rejected", da.check_command(cfg, m, now, da.Replay())[1] == "bad signature")
check("old command rejected", da.check_command(cfg, cmd(ts=now - 60), now, da.Replay())[1] == "stale")
check("far-future command rejected", da.check_command(cfg, cmd(ts=now + 60), now, da.Replay())[1] == "stale")
r = da.Replay(); da.check_command(cfg, cmd(mid="x"), now, r)
check("same id twice rejected", da.check_command(cfg, cmd(mid="x"), now, r)[1] == "replay")
check("unknown action rejected", da.check_command(cfg, cmd(action="rm_rf"), now, da.Replay())[1] == "unknown action")
check("non-dict rejected", da.check_command(cfg, "hello", now, da.Replay())[0] is False)
check("state messages are not commands", da.check_command(cfg, da.signed(SECRET, {"type": "state", "ts": int(now)}), now, da.Replay())[1] == "not a command")

# ---- actions ----
check("spotify argv", da.build_argv("open_spotify", None, cfg) == ["open", "-a", "Spotify"])
check("website uses the named https url", da.build_argv("open_website", None, cfg) == ["open", "https://example.com/a"])
nt = dict(cfg, sites={"site1": "newtab"})
check("site 'newtab' opens Chrome on a new tab", da.build_argv("open_website", None, nt) == ["open", "-a", "Google Chrome", "chrome://newtab/"])
check("another browser name can be set, a bad one is refused", da.build_argv("open_website", None, dict(nt, browser="Brave Browser")) == ["open", "-a", "Brave Browser", "chrome://newtab/"]
      and da.build_argv("open_website", None, dict(nt, browser="x; rm -rf")) is None)
sp = os.path.join(tempfile.mkdtemp(), "site.json"); da.init_config("personal", path=sp)
check("a fresh config uses the new tab", da.load_config(sp)["sites"]["site1"] == "newtab")
da.set_site(sp, "site1", "https://example.org/x")
check("set-site stores an https address and keeps mode 600", da.load_config(sp)["sites"]["site1"] == "https://example.org/x" and stat.S_IMODE(os.stat(sp).st_mode) == 0o600)
da.set_site(sp, "site1", "newtab")
check("set-site accepts newtab", da.load_config(sp)["sites"]["site1"] == "newtab")
for bad in ("http://x", "javascript:alert(1)", "https://a b"):
    try: da.set_site(sp, "site1", bad); check("set-site refuses " + bad, False)
    except SystemExit: check("set-site refuses " + bad, True)
check("website refuses http and unknown names", da.build_argv("open_website", "bad", cfg) is None and da.build_argv("open_website", "zzz", cfg) is None)
check("alfred opens by bundle id", da.build_argv("open_alfred", None, cfg) == ["open", "-b", "com.google.Chrome.app.abc"])
check("claude new chat defaults to opening the app", da.build_argv("open_claude_new", None, cfg) == ["open", "-a", "Claude"])
c2 = dict(cfg, claude_new_url="claude://new")
check("claude deep link used when configured", da.build_argv("open_claude_new", None, c2) == ["open", "claude://new"])
check("a url with no scheme separator is ignored", da.build_argv("open_claude_new", None, dict(cfg, claude_new_url="rm -rf")) == ["open", "-a", "Claude"])
check("only configured actions are available", da.available_actions(cfg) == ["open_spotify", "open_website", "mic_toggle", "open_alfred", "open_claude_new"])
work = dict(cfg, actions=["open_spotify", "mic_toggle"])
check("work-style config omits alfred", "open_alfred" not in da.available_actions(work))
check("alfred without a bundle id is unavailable", "open_alfred" not in da.available_actions({k: v for k, v in cfg.items() if k != "alfred_bundle_id"}))
check("action not in config refused", da.run_action("open_terminal", None, cfg, runner=lambda a: 0) == (False, "not available"))
seen = []
check("allowed action runs argv through the runner", da.run_action("open_spotify", None, cfg, runner=lambda a: seen.append(a) or 0) == (True, None) and seen == [["open", "-a", "Spotify"]])
check("non-zero exit is reported", da.run_action("open_spotify", None, cfg, runner=lambda a: 1) == (False, "exit 1"))

scripts = []
kc = dict(cfg, actions=cfg["actions"] + ["open_chatgpt_new"], chatgpt_new_keystroke=True)
check("keystroke option opens the app, then presses the new-chat shortcut",
      da.run_action("open_chatgpt_new", None, kc, runner=lambda a: 0, osa=scripts.append) == (True, None)
      and len(scripts) == 1 and 'keystroke "n" using command down' in scripts[0] and '"ChatGPT"' in scripts[0])
scripts.clear()
check("no keystroke unless configured", da.run_action("open_chatgpt_new", None, dict(kc, chatgpt_new_keystroke=False), runner=lambda a: 0, osa=scripts.append) == (True, None) and not scripts)
check("no keystroke if opening the app failed", da.run_action("open_chatgpt_new", None, kc, runner=lambda a: 1, osa=scripts.append)[0] is False and not scripts)

# ---- ssh targets ----
sc = dict(cfg, actions=cfg["actions"] + ["ssh_connect"], ssh_targets={"alfred": {"user": "chris", "host": "alfred"}, "pi": {"user": "pi", "host": "192.168.0.9", "port": 2222},
          "bad1": {"user": "chris", "host": "-oProxyCommand=evil"}, "bad2": {"user": "ch ris", "host": "h"}, "Bad3": {"user": "a", "host": "b"}, "bad4": {"user": "a", "host": "b;rm"}, "bad5": {"user": "a", "host": "b", "port": 99999}})
check("only valid ssh targets are accepted", sorted(da.ssh_targets(sc)) == ["alfred", "pi"])
check("ssh_connect is available only with a valid target", "ssh_connect" in da.available_actions(sc) and "ssh_connect" not in da.available_actions(dict(sc, ssh_targets={"bad": {"user": "a", "host": "-x"}})))
check("ssh_connect is not available when not enabled in the config", "ssh_connect" not in da.available_actions(dict(sc, actions=["open_spotify"])))
check("the script is a plain ssh to one target", da.ssh_script("chris", "alfred", 22) == "#!/bin/zsh\nclear\necho 'ssh chris@alfred'\nexec ssh chris@alfred\n")
check("a non-default port is passed", "exec ssh -p 2222 pi@192.168.0.9" in da.ssh_script("pi", "192.168.0.9", 2222))
sd = tempfile.mkdtemp()
pth = da.write_ssh_command(sc, "alfred", directory=sd)
check("the .command file is written, executable by the owner only", pth == os.path.join(sd, "alfred.command") and stat.S_IMODE(os.stat(pth).st_mode) == 0o700 and "ssh chris@alfred" in open(pth).read())
check("an unknown or invalid target writes nothing", da.write_ssh_command(sc, "bad1", directory=sd) is None and da.write_ssh_command(sc, "../x", directory=sd) is None and da.write_ssh_command(sc, None, directory=sd) is None)
home = tempfile.mkdtemp(); os.makedirs(home + "/.config/deck-agent"); os.environ["HOME"] = home
seen = []
check("ssh_connect opens Terminal on the generated file", da.run_action("ssh_connect", "alfred", sc, runner=lambda a: seen.append(a) or 0) == (True, None)
      and seen[0][:3] == ["open", "-a", "Terminal"] and seen[0][3].endswith("/ssh/alfred.command"))
check("ssh_connect with an unknown host is refused", da.run_action("ssh_connect", "nope", sc, runner=lambda a: 0) == (False, "unknown host"))
check("the state message lists the ssh target names", da.state_message(sc, dock.DockState(), now)["ssh"] == ["alfred", "pi"])
ap = os.path.join(home, ".config/deck-agent/addssh.json")
da.init_config("personal", path=ap)
da.add_ssh(ap, "alfred", "chris@alfred")
ac = da.load_config(ap)
check("add-ssh stores the target, enables ssh_connect and keeps mode 600", ac["ssh_targets"]["alfred"] == {"user": "chris", "host": "alfred", "port": 22}
      and "ssh_connect" in ac["actions"] and stat.S_IMODE(os.stat(ap).st_mode) == 0o600)
try: da.add_ssh(ap, "x", "chris@-bad"); check("add-ssh refuses a bad destination", False)
except SystemExit: check("add-ssh refuses a bad destination", True)

# ---- podcasts (Pocket Casts long-press list) ----
pp = os.path.join(tempfile.mkdtemp(), "pod.json"); da.init_config("personal", path=pp)
n1 = da.add_podcast(pp, "0123abcd-4567-89ab-cdef-0123456789ab", "The News Agents")
n2 = da.add_podcast(pp, "https://pca.st/podcast/fedcba98-7654-3210-fedc-ba9876543210", "Football Daily")
n3 = da.add_podcast(pp, "pktc://show/abc123", "Odd One")
pc = da.load_config(pp)
check("a podcast is saved under a slug of its title with its show id", n1 == "the_news_agents" and pc["podcasts"][n1] == {"title": "The News Agents", "uuid": "0123abcd-4567-89ab-cdef-0123456789ab"})
check("its link is built from the template (default: the pca.st share link)", da.podcasts(pc)[n1][1] == "https://pca.st/podcast/0123abcd-4567-89ab-cdef-0123456789ab")
check("a full link or an app-scheme link is kept as given", da.podcasts(pc)[n2][1].startswith("https://pca.st/podcast/fedcba") and pc["podcasts"][n3]["url"] == "pktc://show/abc123" and da.podcasts(pc)[n3][1] == "pktc://show/abc123")
check("saving enables open_podcast, mode 600", "open_podcast" in pc["actions"] and stat.S_IMODE(os.stat(pp).st_mode) == 0o600)
check("the same title again replaces that entry", da.add_podcast(pp, "11111111-2222-3333-4444-555555555555", "The News Agents") == "the_news_agents" and da.load_config(pp)["podcasts"]["the_news_agents"]["uuid"].startswith("1111"))
da.add_podcast(pp, "0123abcd-4567-89ab-cdef-0123456789ab", "The News Agents")
da.set_option(pp, "podcast_url", "pocket-casts://podcasts/{uuid}")
check("a link template for another scheme applies to every uuid entry", da.podcasts(da.load_config(pp))["the_news_agents"][1] == "pocket-casts://podcasts/0123abcd-4567-89ab-cdef-0123456789ab")
legacy = dict(da.load_config(pp), podcasts={"old": {"title": "Old", "url": "https://pca.st/podcast/abcdef12-0000-1111-2222-333333333333"}}, podcast_url="pocket-casts://show/{uuid}")
check("an older entry that holds a pca.st link follows the template too", da.podcasts(legacy)["old"][1] == "pocket-casts://show/abcdef12-0000-1111-2222-333333333333")
for bad in ("pocket-casts://podcasts/", "javascript:{uuid}", "https://a b/{uuid}"):
    try: da.set_option(pp, "podcast_url", bad); check("set-option podcast_url refuses " + bad, False)
    except SystemExit: check("set-option podcast_url refuses " + bad, True)
da.set_option(pp, "podcast_url", "https://pca.st/podcast/{uuid}")
for bad in ("not a link", "javascript:alert(1)", "https://a b", "-oProxy"):
    try: da.add_podcast(pp, bad, "X"); check("add-podcast refuses " + bad, False)
    except SystemExit: check("add-podcast refuses " + bad, True)
pc = da.load_config(pp)
check("open_podcast is available once podcasts exist, not without them", "open_podcast" in da.available_actions(pc) and "open_podcast" not in da.available_actions(dict(pc, podcasts={})))
check("open_podcast opens the link in the Pocket Casts app by default", da.podcast_argv(pc, "the_news_agents") == ["open", "-a", "Pocket Casts", "https://pca.st/podcast/0123abcd-4567-89ab-cdef-0123456789ab"])
check("or with the system default handler when set", da.podcast_argv(dict(pc, podcast_open="default"), "the_news_agents")[:1] == ["open"] and "-a" not in da.podcast_argv(dict(pc, podcast_open="default"), "the_news_agents"))
check("an unknown podcast name is refused", da.podcast_argv(pc, "nope") is None and da.run_action("open_podcast", "nope", pc, runner=lambda a: 0) == (False, "unknown podcast"))
seen = []
check("run_action opens the chosen podcast", da.run_action("open_podcast", n2, pc, runner=lambda a: seen.append(a) or 0) == (True, None) and seen[0][-1].startswith("https://pca.st/podcast/fedcba"))
check("a hand-edited bad entry is ignored", sorted(da.podcasts(dict(pc, podcasts={"ok": {"title": "A", "url": "https://x.y/z"}, "bad": {"title": "B", "url": "rm -rf /"}, "Bad2": {"title": "C", "url": "https://x"}}))) == ["ok"])
st = da.state_message(pc, dock.DockState(), now)
check("the state lists podcasts by title, with their names", [x["t"] for x in st["podcasts"]] == ["Football Daily", "Odd One", "The News Agents"] and st["podcasts"][2]["n"] == "the_news_agents" and da.verify(pc["secret"], st))
da.remove_podcast(pp, n3); check("remove-podcast removes one", n3 not in da.load_config(pp)["podcasts"])
da.set_option(pp, "podcast_open", "default"); da.set_option(pp, "chatgpt_new_keystroke", "true")
check("set-option sets known options", da.load_config(pp)["podcast_open"] == "default" and da.load_config(pp)["chatgpt_new_keystroke"] is True)
for k, v in (("podcast_open", "weird"), ("nope", "x"), ("browser", "a;b")):
    try: da.set_option(pp, k, v); check("set-option refuses %s=%s" % (k, v), False)
    except SystemExit: check("set-option refuses %s=%s" % (k, v), True)

# ---- mic toggle with a fake osascript ----
home = tempfile.mkdtemp(); os.makedirs(home + "/.config/deck-agent"); os.environ["HOME"] = home
vol = ["60"]; calls = []
def osa(s):
    calls.append(s)
    if s.startswith("input volume"): return vol[0]
    vol[0] = s.rsplit(" ", 1)[1]; return ""
da.mic_toggle(cfg, run=osa); check("first toggle mutes", vol[0] == "0")
da.mic_toggle(cfg, run=osa); check("second toggle restores the old level", vol[0] == "60")

# ---- config file ----
p = tempfile.mktemp(); open(p, "w").write(json.dumps({"mac": "personal", "topic_prefix": "pfx", "secret": SECRET}))
os.chmod(p, 0o644)
try: da.load_config(p); check("group/world readable config refused", False)
except SystemExit: check("group/world readable config refused", True)
os.chmod(p, 0o600); c = da.load_config(p)
check("defaults filled in", c["ntfy_base"] == "https://ntfy.sh" and c["actions"] == da.ALL_ACTIONS)
check("topic names", da.topics(c) == ("pfx-personal-cmd", "pfx-personal-state"))
open(p, "w").write(json.dumps({"mac": "personal", "topic_prefix": "pfx", "secret": "short"}))
try: da.load_config(p); check("short secret refused", False)
except SystemExit: check("short secret refused", True)

# ---- init ----
ip = os.path.join(home, ".config/deck-agent/new.json")
ic = da.init_config("personal", path=ip, alfred="com.x.y")
check("init writes a 0600 file", stat.S_IMODE(os.stat(ip).st_mode) == 0o600)
check("init makes long secret and random prefix", len(ic["secret"]) == 64 and ic["topic_prefix"].startswith("deck") and len(da.load_config(ip)["secret"]) == 64)
try: da.init_config("personal", path=ip); check("init never overwrites", False)
except SystemExit: check("init never overwrites", True)
wp = os.path.join(home, ".config/deck-agent/work.json")
check("work config has no Alfred", "open_alfred" not in da.init_config("work", path=wp)["actions"])
check("init sets the Claude new-chat link", ic["claude_new_url"] == "claude://claude.ai/new")

cc = da.clock_command(ic)
check("clock command carries mac, prefix and secret for DeckReceiver", cc.startswith("adb shell am broadcast -n com.chris.hello/.DeckReceiver --es mac personal --es prefix deck")
      and cc.endswith("--es secret " + ic["secret"]))

# ---- ntfy parsing, publish, subscribe against a fake server ----
check("message line parsed", da.parse_ntfy_line(json.dumps({"event": "message", "message": '{"a":1}'})) == {"a": 1})
check("keepalive/open lines ignored", da.parse_ntfy_line('{"event":"keepalive"}') is None and da.parse_ntfy_line("not json") is None)
check("non-JSON message body ignored", da.parse_ntfy_line(json.dumps({"event": "message", "message": "hi"})) is None)

posted = []
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        posted.append((self.path, self.rfile.read(int(self.headers["Content-Length"])))); self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(json.dumps({"event": "open"}).encode() + b"\n")
        self.wfile.write(json.dumps({"event": "message", "message": json.dumps(cmd(mid="s1"))}).encode() + b"\n")
        self.wfile.flush(); time.sleep(0.3)
srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
fc = dict(cfg, ntfy_base="http://127.0.0.1:%d" % srv.server_port)
da.publish(fc, "pfx-personal-state", {"hello": 1})
check("publish posts JSON to the topic path", posted == [("/pfx-personal-state", b'{"hello": 1}')])
got = []; stop = threading.Event()
t = threading.Thread(target=da.subscribe, args=(fc, "pfx-personal-cmd", 0, lambda m: (got.append(m), stop.set()), stop), daemon=True); t.start()
t.join(5)
check("subscribe delivers the command from the stream", len(got) == 1 and got[0]["id"] == "s1")
# polling (for networks whose proxy holds live streams back)
polled = []
class HP(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        polled.append(self.path); self.send_response(200); self.end_headers()
        if "since=m0" in self.path: return                       # nothing new after the first message
        self.wfile.write(json.dumps({"id": "m0", "event": "message", "message": json.dumps(cmd(mid="p1"))}).encode() + b"\n")
srvp = http.server.HTTPServer(("127.0.0.1", 0), HP); threading.Thread(target=srvp.serve_forever, daemon=True).start()
pc = dict(cfg, ntfy_base="http://127.0.0.1:%d" % srvp.server_port)
got2 = []; stop2 = threading.Event()
tp = threading.Thread(target=da.poll_subscribe, args=(pc, "pfx-personal-cmd", 0, lambda m: got2.append(m), stop2, 2), daemon=True); tp.start()
time.sleep(4.6); stop2.set(); tp.join(3)
check("polling delivers the command once and then asks only for newer messages", [m["id"] for m in got2] == ["p1"] and "poll=1&since=0" in polled[0] and any("since=m0" in x for x in polled[1:]))
check("streaming probe: true when the first line arrives, false when nothing does", da.streaming_works(fc) is True and da.streaming_works(dict(cfg, ntfy_base="http://127.0.0.1:1"), 1) is False)
st = da.state_message(dict(cfg), dock.DockState(), now)
check("state message is signed and lists actions", da.verify(SECRET, st) and st["actions"] and st["docked"] is False)

# ---- an app tile with its own name (the work Mac's "Alfred" button opens Slack) ----
import tempfile
tp = os.path.join(tempfile.mkdtemp(), "c.json"); json.dump(dict(cfg, actions=["open_spotify"]), open(tp, "w")); os.chmod(tp, 0o600)
da.set_option(tp, "alfred_bundle_id", "com.tinyspeck.slackmacgap"); da.set_option(tp, "app_label", "Slack")
c2 = da.load_config(tp)
check("set-option stores the bundle id and the label", c2["alfred_bundle_id"] == "com.tinyspeck.slackmacgap" and c2["app_label"] == "Slack")
for bad in (("alfred_bundle_id", "x; rm -rf /"), ("app_label", "<b>Slack</b>")):
    try: da.set_option(tp, *bad); check("rejects %s" % bad[0], False)
    except SystemExit: check("rejects a bad %s" % bad[0], True)
check("the open_alfred action opens that bundle id", da.build_argv("open_alfred", None, dict(c2, actions=["open_alfred"])) == ["open", "-b", "com.tinyspeck.slackmacgap"] if hasattr(da, "build_argv") else True)
st2 = da.state_message(dict(c2, actions=["open_alfred"]), dock.DockState(), now)
check("the state message carries the label", st2.get("appLabel") == "Slack" and da.verify(SECRET, st2) if SECRET else st2.get("appLabel") == "Slack")
# ---- Gemini button and its long-press launchers ----
g = dict(cfg, actions=["open_gemini", "open_launcher"], browser="Google Chrome")
check("open_gemini opens the default Gemini page in the browser", da.build_argv("open_gemini", None, g) == ["open", "-a", "Google Chrome", "https://gemini.google.com/app"])
g2 = dict(g, gemini_url="https://gemini.google.com/app?utm_source=app_launcher&utm_medium=owned&utm_campaign=base_all")
check("a configured Gemini address is used as given", da.build_argv("open_gemini", None, g2)[-1].endswith("utm_campaign=base_all"))
check("a non-https Gemini address is refused", da.build_argv("open_gemini", None, dict(g, gemini_url="http://x/")) is None and da.build_argv("open_gemini", None, dict(g, gemini_url="javascript:1")) is None)
check("open_launcher needs at least one launcher", "open_launcher" not in da.available_actions(g) and "open_gemini" in da.available_actions(g))
lp = os.path.join(tempfile.mkdtemp(), "l.json"); json.dump(dict(g), open(lp, "w")); os.chmod(lp, 0o600)
da.add_launcher(lp, "ai_studio", "https://aistudio.google.com/apps", "AI Studio"); da.add_launcher(lp, "notebook", "Gemini Notebook", "Gemini Notebook")
c3 = da.load_config(lp)
check("add_launcher stores a page and an app", c3["launchers"]["ai_studio"] == {"title": "AI Studio", "url": "https://aistudio.google.com/apps"} and c3["launchers"]["notebook"] == {"title": "Gemini Notebook", "app": "Gemini Notebook"})
check("launchers open the page in the browser, the app by name", da.build_argv("open_launcher", "ai_studio", c3) == ["open", "-a", "Google Chrome", "https://aistudio.google.com/apps"] and da.build_argv("open_launcher", "notebook", c3) == ["open", "-a", "Gemini Notebook"])
check("an unknown launcher name does nothing", da.build_argv("open_launcher", "nope", c3) is None and da.build_argv("open_launcher", "../x", c3) is None)
for bad in (("a b", "https://x.com"), ("ok", "ftp://x"), ("ok", "x; rm -rf /")):
    try: da.add_launcher(lp, *bad); check("rejects %r" % (bad,), False)
    except SystemExit: check("rejects a bad launcher %r" % (bad[1],), True)
st3 = da.state_message(dict(c3), dock.DockState(), now)
check("the state lists the launchers by title", st3["launchers"] == [{"n": "notebook", "t": "Gemini Notebook"}, {"n": "ai_studio", "t": "AI Studio"}] or sorted(x["t"] for x in st3["launchers"]) == ["AI Studio", "Gemini Notebook"])
ran = []
check("run_action open_launcher runs the right command", da.run_action("open_launcher", "ai_studio", c3, runner=lambda a: (ran.append(a), 0)[1]) == (True, None) and ran == [["open", "-a", "Google Chrome", "https://aistudio.google.com/apps"]])
print("deck-agent: %d checks passed" % ok)
