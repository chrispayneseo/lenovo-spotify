#!/usr/bin/env python3
"""Deck agent: runs a fixed whitelist of named actions on this Mac when the
clock asks (via ntfy), and reports whether the Mac is docked (Ethernet).

Standard library only. Outbound connections only; no listening port.
Config: ~/.config/deck-agent/config.json (chmod 600, never committed).
"""
import hashlib, hmac, json, os, plistlib, signal, stat, subprocess, sys, threading, time, urllib.request, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dock

CONFIG_PATH = os.path.expanduser("~/.config/deck-agent/config.json")
MAX_AGE = 30          # seconds a command stays valid
FUTURE_SLACK = 5
ALL_ACTIONS = ["open_spotify", "open_pocketcasts", "open_website", "open_claude_new",
               "open_chatgpt_new", "open_terminal", "mic_toggle", "open_alfred"]


# ---- signing -------------------------------------------------------------
def _canon(obj):
    return json.dumps({k: v for k, v in obj.items() if k != "sig"}, sort_keys=True, separators=(",", ":")).encode()


def sign(secret, obj):
    return hmac.new(secret.encode(), _canon(obj), hashlib.sha256).hexdigest()


def signed(secret, obj):
    out = dict(obj); out["sig"] = sign(secret, obj); return out


def verify(secret, obj):
    sig = obj.get("sig")
    return isinstance(sig, str) and hmac.compare_digest(sig, sign(secret, obj))


# ---- config --------------------------------------------------------------
def load_config(path=CONFIG_PATH):
    st = os.stat(path)
    if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise SystemExit("%s must not be readable by others (chmod 600)" % path)
    with open(path) as f:
        cfg = json.load(f)
    for k in ("mac", "topic_prefix", "secret"):
        if not cfg.get(k):
            raise SystemExit("config missing %r" % k)
    if len(cfg["secret"]) < 32:
        raise SystemExit("secret must be at least 32 characters (use: deck_agent.py gen-secret)")
    cfg.setdefault("ntfy_base", "https://ntfy.sh")
    cfg.setdefault("actions", list(ALL_ACTIONS))
    cfg.setdefault("sites", {})
    cfg.setdefault("heartbeat_interval", 600)
    return cfg


def topics(cfg):
    p = "%s-%s" % (cfg["topic_prefix"], cfg["mac"])
    return p + "-cmd", p + "-state"


# ---- actions -------------------------------------------------------------
def _app(name):
    return ["open", "-a", name]


def build_argv(action, arg, cfg):
    """argv list for an open-style action, or None if not configured / not allowed."""
    if action == "open_spotify": return _app("Spotify")
    if action == "open_pocketcasts": return _app("Pocket Casts")
    if action == "open_terminal": return _app("Terminal")
    if action == "open_website":
        url = cfg["sites"].get(arg or "site1")
        return ["open", url] if isinstance(url, str) and url.startswith("https://") else None
    if action in ("open_claude_new", "open_chatgpt_new"):
        key = "claude_new_url" if action == "open_claude_new" else "chatgpt_new_url"
        app = "Claude" if action == "open_claude_new" else "ChatGPT"
        url = cfg.get(key)       # deep link, only if tested and configured
        if isinstance(url, str) and url.split(":", 1)[0].isalnum() and "://" in url:
            return ["open", url]
        return _app(app)
    if action == "open_alfred":
        b = cfg.get("alfred_bundle_id")
        return ["open", "-b", b] if b else None
    return None


def available_actions(cfg):
    out = []
    for a in cfg["actions"]:
        if a == "mic_toggle" or (a in ALL_ACTIONS and build_argv(a, None, cfg)):
            out.append(a)
    return out


def _osa(script):
    return subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=5).stdout.strip()


def mic_muted():
    try: return _osa("input volume of (get volume settings)") == "0"
    except (OSError, subprocess.SubprocessError): return False


def mic_toggle(cfg, run=_osa):
    """Mute (input volume 0, remembering the old level) or restore it."""
    state = os.path.expanduser("~/.config/deck-agent/mic-level")
    cur = run("input volume of (get volume settings)")
    if cur != "0":
        with open(state, "w") as f: f.write(cur or "75")
        run("set volume input volume 0")
    else:
        try: prev = int(open(state).read().strip())
        except (OSError, ValueError): prev = 75
        run("set volume input volume %d" % max(1, min(100, prev)))


def new_chat_script(app):
    """AppleScript: wait for `app` to be frontmost, then press Command-N (a new chat)."""
    return ('tell application "%s" to activate\n'
            'tell application "System Events"\n'
            '  repeat 40 times\n'
            '    if (name of first process whose frontmost is true) is "%s" then exit repeat\n'
            '    delay 0.25\n'
            '  end repeat\n'
            '  if (name of first process whose frontmost is true) is "%s" then\n'
            '    delay 1\n'
            '    keystroke "n" using command down\n'
            '  end if\n'
            'end tell' % (app, app, app))


def run_action(action, arg, cfg, runner=None, osa=None):
    if action not in available_actions(cfg):
        return False, "not available"
    if action == "mic_toggle":
        try: mic_toggle(cfg); return True, None
        except (OSError, subprocess.SubprocessError) as e: return False, str(e)[:80]
    argv = build_argv(action, arg, cfg)
    try:
        r = (runner or (lambda a: subprocess.run(a, capture_output=True, timeout=10).returncode))(argv)
        if r == 0 and action == "open_chatgpt_new" and cfg.get("chatgpt_new_keystroke"):
            # needs Accessibility permission for the process running the agent
            (osa or _osa)(new_chat_script("ChatGPT"))
        return r == 0, None if r == 0 else "exit %s" % r
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)[:80]


# ---- command check -------------------------------------------------------
class Replay:
    def __init__(self): self.seen = {}
    def fresh(self, mid, now):
        self.seen = {k: t for k, t in self.seen.items() if now - t < MAX_AGE * 2}
        if mid in self.seen: return False
        self.seen[mid] = now; return True


def check_command(cfg, msg, now, replay):
    """Returns (ok, reason). Does not run anything."""
    if not isinstance(msg, dict) or msg.get("type") != "cmd": return False, "not a command"
    if not verify(cfg["secret"], msg): return False, "bad signature"
    ts = msg.get("ts")
    if not isinstance(ts, (int, float)) or ts < now - MAX_AGE or ts > now + FUTURE_SLACK: return False, "stale"
    if not isinstance(msg.get("id"), str) or not replay.fresh(msg["id"], now): return False, "replay"
    if msg.get("action") not in ALL_ACTIONS: return False, "unknown action"
    return True, None


# ---- ntfy ----------------------------------------------------------------
def publish(cfg, topic, obj, timeout=10):
    req = urllib.request.Request("%s/%s" % (cfg["ntfy_base"], topic), data=json.dumps(obj).encode(), method="POST")
    urllib.request.urlopen(req, timeout=timeout).read()


def parse_ntfy_line(line):
    """The JSON payload carried in one ntfy stream line, or None."""
    try: ev = json.loads(line)
    except ValueError: return None
    if not isinstance(ev, dict) or ev.get("event") != "message": return None
    try: inner = json.loads(ev.get("message", ""))
    except ValueError: return None
    return inner if isinstance(inner, dict) else None


def subscribe(cfg, topic, since, on_msg, stop):
    """Stream a topic until `stop` is set; reconnects with backoff."""
    delay = 1
    while not stop.is_set():
        try:
            url = "%s/%s/json?since=%d" % (cfg["ntfy_base"], topic, since)
            with urllib.request.urlopen(url, timeout=90) as r:
                delay = 1
                for raw in r:
                    if stop.is_set(): return
                    m = parse_ntfy_line(raw.decode("utf-8", "replace"))
                    if m: on_msg(m)
        except (OSError, ValueError):
            pass
        stop.wait(delay); delay = min(delay * 2, 60)


# ---- main loop -----------------------------------------------------------
def state_message(cfg, ds, now):
    return signed(cfg["secret"], {"type": "state", "v": 1, "mac": cfg["mac"], "docked": ds.docked,
                                  "dockedSince": ds.since, "actions": available_actions(cfg),
                                  "micMuted": mic_muted(), "online": True, "ts": int(now)})


def run(cfg):
    cmd_topic, state_topic = topics(cfg)
    ds, replay, stop = dock.DockState(), Replay(), threading.Event()
    ds.start(dock.raw_docked(), time.time())
    log = lambda s: print(time.strftime("%H:%M:%S"), s, flush=True)

    def send_state():
        try: publish(cfg, state_topic, state_message(cfg, ds, time.time()))
        except OSError as e: log("state publish failed: %s" % e)

    def on_cmd(msg):
        ok, why = check_command(cfg, msg, time.time(), replay)
        if not ok:
            log("rejected command: %s" % why); return
        ok, err = run_action(msg["action"], msg.get("arg"), cfg)
        log("%s %s" % (msg["action"], "ok" if ok else "failed: %s" % err))
        try: publish(cfg, state_topic, signed(cfg["secret"], {"type": "ack", "v": 1, "mac": cfg["mac"], "id": msg["id"],
                                                              "ok": ok, "err": err, "ts": int(time.time())}))
        except OSError: pass
        send_state()

    threading.Thread(target=subscribe, args=(cfg, cmd_topic, int(time.time()), on_cmd, stop), daemon=True).start()

    def bye(*_):
        stop.set()
        try: publish(cfg, state_topic, signed(cfg["secret"], {"type": "state", "v": 1, "mac": cfg["mac"], "docked": False,
                                                              "dockedSince": None, "actions": [], "micMuted": False,
                                                              "online": False, "ts": int(time.time())}), timeout=3)
        except OSError: pass
        sys.exit(0)
    signal.signal(signal.SIGTERM, bye); signal.signal(signal.SIGINT, bye)

    log("deck agent '%s' started; docked=%s" % (cfg["mac"], ds.docked))
    send_state()
    last_beat, last_sleep_check = time.time(), time.time()
    while True:
        time.sleep(5)
        now = time.time()
        woke = now - last_sleep_check > 30          # the Mac slept: say where we are straight away
        last_sleep_check = now
        changed = ds.update(dock.raw_docked(), now)
        if changed: log("docked=%s" % ds.docked)
        if changed or woke or now - last_beat >= cfg["heartbeat_interval"]:
            send_state(); last_beat = now


def init_config(mac, path=CONFIG_PATH, alfred=None):
    """Write a fresh config (new topic prefix and secret) readable only by this user."""
    if os.path.exists(path):
        raise SystemExit("%s already exists; not overwriting" % path)
    cfg = {"mac": mac, "topic_prefix": "deck" + uuid.uuid4().hex[:20], "secret": uuid.uuid4().hex + uuid.uuid4().hex,
           "ntfy_base": "https://ntfy.sh", "actions": list(ALL_ACTIONS), "sites": {"site1": "https://example.com"},
           "alfred_bundle_id": alfred, "claude_new_url": "claude://claude.ai/new", "chatgpt_new_url": None,
           "heartbeat_interval": 600}
    if mac != "personal":
        cfg["actions"] = [a for a in cfg["actions"] if a != "open_alfred"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f, indent=2); f.write("\n")
    return cfg


def clock_command(cfg):
    return ("adb shell am broadcast -n com.chris.hello/.DeckReceiver --es mac %s --es prefix %s --es secret %s"
            % (cfg["mac"], cfg["topic_prefix"], cfg["secret"]))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "run"
    if cmd == "gen-secret":
        print(uuid.uuid4().hex + uuid.uuid4().hex)
    elif cmd == "status":
        raw = dock.raw_docked()
        print(json.dumps({"docked_now": raw}))
    elif cmd == "urlschemes":
        # read-only: which URL schemes does an app register? e.g. urlschemes /Applications/Claude.app
        with open(os.path.join(argv[2], "Contents", "Info.plist"), "rb") as f:
            info = plistlib.load(f)
        print(json.dumps([s for t in info.get("CFBundleURLTypes", []) for s in t.get("CFBundleURLSchemes", [])]))
    elif cmd == "init":
        mac = argv[2] if len(argv) > 2 else "personal"
        if mac not in ("personal", "work"): raise SystemExit("mac must be personal or work")
        init_config(mac, alfred=argv[3] if len(argv) > 3 else None)
        print("wrote %s (secrets inside; do not share or commit it)" % CONFIG_PATH)
    elif cmd == "clock-command":
        # the adb command that points the clock at this Mac (contains the secret: run it on the Dell, do not paste it anywhere else)
        cfg = load_config(argv[2] if len(argv) > 2 else CONFIG_PATH)
        print(clock_command(cfg))
    elif cmd == "run":
        run(load_config(argv[2] if len(argv) > 2 else CONFIG_PATH))
    else:
        raise SystemExit("usage: deck_agent.py [init <personal|work> [alfred-bundle-id]|clock-command|run [config]|status|gen-secret|urlschemes <App.app>]")


if __name__ == "__main__":
    main(sys.argv)
