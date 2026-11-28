#!/usr/bin/env python3
"""Deck agent: runs a fixed whitelist of named actions on this Mac when the
clock asks (via ntfy), and reports whether the Mac is docked (Ethernet).

Standard library only. Outbound connections only; no listening port.
Config: ~/.config/deck-agent/config.json (chmod 600, never committed).
"""
import hashlib, hmac, json, os, plistlib, re, shlex, signal, stat, subprocess, sys, threading, time, urllib.request, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dock

CONFIG_PATH = os.path.expanduser("~/.config/deck-agent/config.json")
MAX_AGE = 30          # seconds a command stays valid
FUTURE_SLACK = 5
ALL_ACTIONS = ["open_spotify", "open_pocketcasts", "open_website", "open_claude_new",
               "open_chatgpt_new", "open_terminal", "mic_toggle", "open_alfred", "ssh_connect", "open_podcast", "open_gemini", "open_launcher"]
_UUID = re.compile(r"[0-9a-fA-F-]{8,40}\Z")
_LINK = re.compile(r"[a-z][a-z0-9+.-]{1,20}://[^\s]{1,280}\Z")
_APP = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .-]{0,39}\Z")
_NAME = re.compile(r"[a-z0-9_]{1,24}\Z")
_USER = re.compile(r"[A-Za-z_][A-Za-z0-9._-]{0,31}\Z")
_HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}\Z")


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


DEFAULT_GEMINI_URL = "https://gemini.google.com/app"


def launchers(cfg):
    """{key: (title, kind, target)} for the valid entries of cfg["launchers"]: an https page ("url") or an installed app ("app")."""
    out = {}
    for key, e in (cfg.get("launchers") or {}).items():
        try:
            title = str(e.get("title") or key)[:30]
            if e.get("url") and str(e["url"]).startswith("https://") and " " not in str(e["url"]) and len(str(e["url"])) < 500: kind, target = "url", str(e["url"])
            elif e.get("app") and _APP.match(str(e["app"])): kind, target = "app", str(e["app"])
            else: continue
        except (TypeError, AttributeError): continue
        if _NAME.match(key): out[key] = (title, kind, target)
    return out


def _browser_open(cfg, url):
    b = cfg.get("browser", "Google Chrome")
    return ["open", "-a", b, url] if isinstance(b, str) and _APP.match(b) else ["open", url]


def build_argv(action, arg, cfg):
    """argv list for an open-style action, or None if not configured / not allowed."""
    if action == "open_spotify": return _app("Spotify")
    if action == "open_pocketcasts": return _app("Pocket Casts")
    if action == "open_terminal": return _app("Terminal")
    if action == "open_gemini":
        u = cfg.get("gemini_url", DEFAULT_GEMINI_URL)
        return _browser_open(cfg, u) if isinstance(u, str) and u.startswith("https://") and " " not in u and len(u) < 500 else None
    if action == "open_launcher":
        e = launchers(cfg).get(arg or "")
        if not e: return None
        return _browser_open(cfg, e[2]) if e[1] == "url" else _app(e[2])
    if action == "open_website":
        url = cfg["sites"].get(arg or "site1")
        if url == "newtab":                  # the button just opens Chrome on a new tab
            b = cfg.get("browser", "Google Chrome")
            return ["open", "-a", b, "chrome://newtab/"] if isinstance(b, str) and _APP.match(b) else None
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


DEFAULT_PODCAST_URL = "https://pca.st/podcast/{uuid}"
_PCAST = re.compile(r"https://pca\.st/podcast/([0-9a-fA-F-]{8,40})\Z")


def podcasts(cfg):
    """{name: (title, url)} for the valid entries of cfg["podcasts"]. An entry holds a show uuid (its link is built from cfg["podcast_url"],
    a template with {uuid}) or a full link of its own. Older entries that hold a pca.st link are treated as uuid entries."""
    out, tmpl = {}, cfg.get("podcast_url", DEFAULT_PODCAST_URL)
    for name, e in (cfg.get("podcasts") or {}).items():
        try:
            title = str(e["title"])[:60]
            uuid = e.get("uuid") or (_PCAST.match(str(e.get("url", ""))) or [None, None])[1]
            url = tmpl.replace("{uuid}", str(uuid)) if uuid and _UUID.match(str(uuid)) else str(e["url"])
        except (KeyError, TypeError, AttributeError): continue
        if _NAME.match(name) and _LINK.match(url) and title: out[name] = (title, url)
    return out


def podcast_argv(cfg, name):
    """argv for opening one saved podcast: handed to the Pocket Casts app ("app", default) or to the system default handler ("default")."""
    e = podcasts(cfg).get(name or "")
    if not e: return None
    if cfg.get("podcast_open", "app") == "default": return ["open", e[1]]
    return ["open", "-a", "Pocket Casts", e[1]]


def ssh_targets(cfg):
    """{name: (user, host, port)} for the valid entries of cfg["ssh_targets"]; anything odd is ignored (it ends up on a command line)."""
    out = {}
    for name, t in (cfg.get("ssh_targets") or {}).items():
        try:
            user, host, port = str(t["user"]), str(t["host"]), int(t.get("port", 22))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if _NAME.match(name) and _USER.match(user) and _HOST.match(host) and 1 <= port <= 65535:
            out[name] = (user, host, port)
    return out


def ssh_script(user, host, port):
    """Contents of the .command file that Terminal runs: just ssh to one fixed, validated target."""
    dest = shlex.quote("%s@%s" % (user, host))
    return "#!/bin/zsh\nclear\necho %s\nexec ssh %s%s\n" % (shlex.quote("ssh " + "%s@%s" % (user, host)), "" if port == 22 else "-p %d " % port, dest)


def write_ssh_command(cfg, name, directory=None):
    """Writes (mode 700) and returns the path of the .command file for a configured target, or None."""
    t = ssh_targets(cfg).get(name or "")
    if not t: return None
    d = directory or os.path.expanduser("~/.config/deck-agent/ssh")
    os.makedirs(d, mode=0o700, exist_ok=True)
    path = os.path.join(d, name + ".command")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o700)
    with os.fdopen(fd, "w") as f: f.write(ssh_script(*t))
    os.chmod(path, 0o700)
    return path


def available_actions(cfg):
    out = []
    for a in cfg["actions"]:
        if a == "mic_toggle" or (a == "ssh_connect" and ssh_targets(cfg)) or (a == "open_podcast" and podcasts(cfg)) or (a == "open_launcher" and launchers(cfg)) \
                or (a in ALL_ACTIONS and a not in ("ssh_connect", "open_podcast", "open_launcher") and build_argv(a, None, cfg)):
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
    if action == "ssh_connect":
        path = write_ssh_command(cfg, arg)
        if not path: return False, "unknown host"
        argv = ["open", "-a", "Terminal", path]
    elif action == "open_podcast":
        argv = podcast_argv(cfg, arg)
        if not argv: return False, "unknown podcast"
    else:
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


def streaming_works(cfg, timeout=8):
    """True when a live ntfy stream delivers its first line (the 'open' event) quickly. Some company proxies hold the response back until
    it ends, so nothing ever arrives: then the agent polls instead."""
    try:
        url = "%s/probe-%s/json" % (cfg["ntfy_base"], uuid.uuid4().hex[:12])
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return bool(r.readline())
    except (OSError, ValueError):
        return False


def poll_subscribe(cfg, topic, since, on_msg, stop, interval=5):
    """Like subscribe(), but with ordinary requests (poll=1) every `interval` seconds: works through proxies that break live streams.
    ntfy.sh allows about one request every 5 s over time, so a 429 slows it down and it speeds up again afterwards."""
    last, wait = None, max(2, int(interval))
    while not stop.is_set():
        try:
            url = "%s/%s/json?poll=1&since=%s" % (cfg["ntfy_base"], topic, last if last else since)
            with urllib.request.urlopen(url, timeout=15) as r:
                for raw in r:
                    line = raw.decode("utf-8", "replace")
                    try: ev = json.loads(line)
                    except ValueError: continue
                    if isinstance(ev, dict) and ev.get("event") == "message" and ev.get("id"): last = ev["id"]
                    m = parse_ntfy_line(line)
                    if m: on_msg(m)
            wait = max(2, int(interval))
        except urllib.error.HTTPError as e:
            if e.code == 429: wait = min(wait * 2, 30)
        except (OSError, ValueError):
            pass
        stop.wait(wait)


def subscribe_auto(cfg, topic, since, on_msg, stop, log=lambda s: None):
    """Live stream when it works; otherwise (or with "poll_seconds" in the config) polling."""
    n = int(cfg.get("poll_seconds") or 0)
    if n: log("polling every %d s (poll_seconds in the config)" % n); return poll_subscribe(cfg, topic, since, on_msg, stop, n)
    if streaming_works(cfg): log("live connection to ntfy works"); return subscribe(cfg, topic, since, on_msg, stop)
    log("live connection to ntfy is blocked on this network; polling every 5 s instead (commands may take a few seconds longer)")
    return poll_subscribe(cfg, topic, since, on_msg, stop, 5)


# ---- main loop -----------------------------------------------------------
def state_message(cfg, ds, now):
    return signed(cfg["secret"], {"type": "state", "v": 1, "mac": cfg["mac"], "docked": ds.docked,
                                  "dockedSince": ds.since, "actions": available_actions(cfg), "ssh": sorted(ssh_targets(cfg)),
                                  **({"appLabel": cfg["app_label"]} if isinstance(cfg.get("app_label"), str) and re.match(r"[A-Za-z0-9][A-Za-z0-9 ]{0,11}\Z", cfg["app_label"]) else {}),
                                  "launchers": [{"n": n, "t": launchers(cfg)[n][0]} for n in sorted(launchers(cfg), key=lambda k: launchers(cfg)[k][0].lower())],
                                  "podcasts": [{"n": n, "t": podcasts(cfg)[n][0]} for n in sorted(podcasts(cfg), key=lambda k: podcasts(cfg)[k][0].lower())],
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

    threading.Thread(target=subscribe_auto, args=(cfg, cmd_topic, int(time.time()), on_cmd, stop, log), daemon=True).start()

    def bye(*_):
        stop.set()
        try: publish(cfg, state_topic, signed(cfg["secret"], {"type": "state", "v": 1, "mac": cfg["mac"], "docked": False,
                                                              "dockedSince": None, "actions": [], "ssh": [], "podcasts": [], "micMuted": False,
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
           "ntfy_base": "https://ntfy.sh", "actions": list(ALL_ACTIONS), "sites": {"site1": "newtab"},
           "alfred_bundle_id": alfred, "claude_new_url": "claude://claude.ai/new", "chatgpt_new_url": None,
           "heartbeat_interval": 600}
    if mac != "personal":
        cfg["actions"] = [a for a in cfg["actions"] if a != "open_alfred"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f, indent=2); f.write("\n")
    return cfg


def add_ssh(path, name, dest):
    """Adds one SSH target to the config file (keeps its 600 mode). dest = user@host or user@host:port."""
    m = re.match(r"([^@\s]+)@([^:\s]+)(?::(\d+))?\Z", dest)
    if not m: raise SystemExit("destination must look like user@host or user@host:port")
    user, host, port = m.group(1), m.group(2), int(m.group(3) or 22)
    cfg = load_config(path)
    cfg.setdefault("ssh_targets", {})[name] = {"user": user, "host": host, "port": port}
    if name not in ssh_targets(cfg): raise SystemExit("not accepted: name must be [a-z0-9_]{1,24}, user/host letters, digits . _ - only")
    if "ssh_connect" not in cfg["actions"]: cfg["actions"].append("ssh_connect")
    tmp = path + ".new"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(cfg, f, indent=2); f.write("\n")
    os.replace(tmp, path)


def add_launcher(path, key, target, title=None):
    """Saves one entry of the Gemini button's long-press list: target = an https page or the name of an installed app."""
    if not _NAME.match(key): raise SystemExit("key must be [a-z0-9_]{1,24}")
    e = {"title": (title or key)[:30]}
    if target.startswith("https://") and " " not in target and len(target) < 500: e["url"] = target
    elif _APP.match(target): e["app"] = target
    else: raise SystemExit("target must be an https:// address or an app name like Gemini Notebook")
    cfg = load_config(path)
    cfg.setdefault("launchers", {})[key] = e
    for a in ("open_gemini", "open_launcher"):
        if a not in cfg["actions"]: cfg["actions"].append(a)
    _write_config(path, cfg)


def _write_config(path, cfg):
    tmp = path + ".new"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(cfg, f, indent=2); f.write("\n")
    os.replace(tmp, path)


def add_podcast(path, ref, title):
    """Saves one podcast for the Pocket Casts long-press list. ref = a Pocket Casts show uuid (turned into a share link) or a link."""
    title = title.strip()
    if not title or len(title) > 60: raise SystemExit("give a title of 1-60 characters")
    cfg = load_config(path)
    entry = {"title": title}
    if _UUID.match(ref): entry["uuid"] = ref
    elif _LINK.match(ref): entry["url"] = ref
    else: raise SystemExit("not a link I can open: use a show uuid or something like https://... or an app link")
    existing = cfg.setdefault("podcasts", {})
    base = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:22] or "podcast"
    name = next((k for k, v in existing.items() if v.get("title") == title), None)        # the same title again replaces that entry
    if name is None:
        name, n = base, 2
        while name in existing: name = "%s_%d" % (base[:20], n); n += 1
    existing[name] = entry
    if "open_podcast" not in cfg["actions"]: cfg["actions"].append("open_podcast")
    _write_config(path, cfg)
    return name


def remove_podcast(path, name):
    cfg = load_config(path)
    if name not in (cfg.get("podcasts") or {}): raise SystemExit("no podcast called %r" % name)
    del cfg["podcasts"][name]; _write_config(path, cfg)


_OPTIONS = {"podcast_open": lambda v: v in ("app", "default"), "browser": lambda v: bool(_APP.match(v)),
            "chatgpt_new_keystroke": lambda v: v in ("true", "false"), "poll_seconds": lambda v: v.isdigit() and 2 <= int(v) <= 60, "gemini_url": lambda v: v.startswith("https://") and " " not in v and len(v) < 500, "alfred_bundle_id": lambda v: bool(re.match(r"[A-Za-z0-9][A-Za-z0-9.-]{2,79}\Z", v)), "app_label": lambda v: bool(re.match(r"[A-Za-z0-9][A-Za-z0-9 ]{0,11}\Z", v)),
            "podcast_url": lambda v: "{uuid}" in v and bool(_LINK.match(v.replace("{uuid}", "00000000")))}


def set_option(path, key, value):
    """Sets one of a few known options in the config file."""
    if key not in _OPTIONS: raise SystemExit("unknown option; allowed: " + ", ".join(sorted(_OPTIONS)))
    if not _OPTIONS[key](value): raise SystemExit("not an allowed value for %s" % key)
    cfg = load_config(path)
    cfg[key] = (value == "true") if key == "chatgpt_new_keystroke" else (int(value) if key == "poll_seconds" else value)
    _write_config(path, cfg)


def set_site(path, name, url):
    """Sets one named site in the config file (keeps its 600 mode). url = an https:// address, or "newtab" for a new Chrome tab."""
    if not _NAME.match(name): raise SystemExit("name must be [a-z0-9_]{1,24}")
    if url != "newtab" and not (url.startswith("https://") and " " not in url and len(url) < 500):
        raise SystemExit("url must be https://... without spaces, or the word newtab")
    cfg = load_config(path)
    cfg.setdefault("sites", {})[name] = url
    tmp = path + ".new"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(cfg, f, indent=2); f.write("\n")
    os.replace(tmp, path)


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
    elif cmd == "add-ssh":
        # deck_agent.py add-ssh <name> <user@host[:port]>   (then restart the agent)
        if len(argv) < 4: raise SystemExit("usage: deck_agent.py add-ssh <name> <user@host[:port]>")
        add_ssh(CONFIG_PATH, argv[2], argv[3])
        print("added ssh target %r; restart the agent: launchctl kickstart -k gui/$(id -u)/com.chris.deck-agent" % argv[2])
    elif cmd == "add-podcast":
        # deck_agent.py add-podcast <uuid | https://... | scheme://...> <title...>   (then restart the agent)
        if len(argv) < 4: raise SystemExit("usage: deck_agent.py add-podcast <uuid-or-link> <title>")
        name = add_podcast(CONFIG_PATH, argv[2], " ".join(argv[3:]))
        print("added podcast %r as %r; restart the agent: launchctl kickstart -k gui/$(id -u)/com.chris.deck-agent" % (" ".join(argv[3:]), name))
    elif cmd == "remove-podcast":
        if len(argv) < 3: raise SystemExit("usage: deck_agent.py remove-podcast <name>")
        remove_podcast(CONFIG_PATH, argv[2]); print("removed; restart the agent")
    elif cmd == "add-launcher":
        # deck_agent.py add-launcher <key> <https-address | App Name> [title...]   (then restart the agent)
        if len(argv) < 4: raise SystemExit("usage: deck_agent.py add-launcher <key> <https://address or App Name> [title]")
        add_launcher(CONFIG_PATH, argv[2], argv[3], " ".join(argv[4:]) or None); print("added; restart the agent")
    elif cmd == "enable" or cmd == "disable":
        # deck_agent.py enable|disable <action> [<action> ...]   (then restart the agent)
        if len(argv) < 3: raise SystemExit("usage: deck_agent.py %s <action> ...   actions: %s" % (cmd, ", ".join(ALL_ACTIONS)))
        cfg = load_config(CONFIG_PATH)
        for a in argv[2:]:
            if a not in ALL_ACTIONS: raise SystemExit("unknown action %r; allowed: %s" % (a, ", ".join(ALL_ACTIONS)))
            if cmd == "enable" and a not in cfg["actions"]: cfg["actions"].append(a)
            if cmd == "disable": cfg["actions"] = [x for x in cfg["actions"] if x != a]
        _write_config(CONFIG_PATH, cfg); print("actions now: %s; restart the agent" % ", ".join(cfg["actions"]))
    elif cmd == "set-option":
        if len(argv) < 4: raise SystemExit("usage: deck_agent.py set-option <podcast_open|browser|chatgpt_new_keystroke|poll_seconds|alfred_bundle_id|app_label|podcast_url> <value>")
        set_option(CONFIG_PATH, argv[2], argv[3]); print("set %s; restart the agent: launchctl kickstart -k gui/$(id -u)/com.chris.deck-agent" % argv[2])
    elif cmd == "set-site":
        # deck_agent.py set-site <name> <https://url | newtab>   (then restart the agent)
        if len(argv) < 4: raise SystemExit("usage: deck_agent.py set-site <name> <https://url|newtab>")
        set_site(CONFIG_PATH, argv[2], argv[3])
        print("site %r set; restart the agent: launchctl kickstart -k gui/$(id -u)/com.chris.deck-agent" % argv[2])
    elif cmd == "clock-command":
        # the adb command that points the clock at this Mac (contains the secret: run it on the Dell, do not paste it anywhere else)
        cfg = load_config(argv[2] if len(argv) > 2 else CONFIG_PATH)
        print(clock_command(cfg))
    elif cmd == "run":
        run(load_config(argv[2] if len(argv) > 2 else CONFIG_PATH))
    else:
        raise SystemExit("usage: deck_agent.py [init <personal|work> [alfred-bundle-id]|add-ssh <name> <user@host>|add-podcast <uuid|link> <title>|remove-podcast <name>|add-launcher <key> <address-or-app> [title]|enable|disable <action>...|set-option <key> <value>|set-site <name> <https://url|newtab>|clock-command|run [config]|status|gen-secret|urlschemes <App.app>]")


if __name__ == "__main__":
    main(sys.argv)
