"""Config for the Home pages (Media and Status): which Home Assistant entities and which media apps to read. Standard library only.

The file (default ~/work/clock-voice/home.json, or $HOME_CONFIG) holds NO secrets: it names the environment variables that do (token_env,
key_env, user_env, pass_env), and those live in the Dell's 600 env file. See home.example.json. Only private-network addresses are accepted
(an IP literal in a private/loopback range, or the name "localhost"; any other hostname only when the file says "allow_hostnames": true).

"internet_check": false switches off the Dell's own internet check (see status.py); it is on by default.

load() returns None when there is no file (silent), or when the file is unusable (one log line saying why, never a secret). A service whose
address is refused or whose environment variable is missing is left out, and the log names the VARIABLE, not its value.
"""
import ipaddress, json, os
from urllib.parse import urlparse

DEFAULT_PATH = "~/work/clock-voice/home.json"
DEFAULT_THRESHOLDS = {"disk_warn": 80, "disk_bad": 92, "clock_storage_warn": 80, "temp_warn": 75}
SERVICE_SECRETS = {"sonarr": {"key": "key_env"}, "radarr": {"key": "key_env"},
                   "qbittorrent": {"user": "user_env", "password": "pass_env"}, "plex": {"token": "token_env"}}


def url_ok(url, allow_hostnames=False):
    """True for an http(s) address on a private/loopback IP literal (or, if allowed, any hostname)."""
    try:
        u = urlparse(str(url))
        host = u.hostname
    except ValueError:
        return False
    if u.scheme not in ("http", "https") or not host:
        return False
    if host == "localhost":                       # the loopback name itself (not names that merely start with it)
        return True
    try:
        a = ipaddress.ip_address(host)
        return a.is_private or a.is_loopback
    except ValueError:
        return bool(allow_hostnames)


def load(env, path=None, log=lambda *a: None):
    path = os.path.expanduser(path or env.get("HOME_CONFIG") or DEFAULT_PATH)
    if not os.path.exists(path):
        return None
    try:
        with open(path) as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            raise ValueError("the top level must be an object")
    except (OSError, ValueError) as e:                  # json.JSONDecodeError is a ValueError
        log("home config unusable (%s): home pages off" % type(e).__name__)
        return None
    allow = raw.get("allow_hostnames") is True

    ha = None
    h = raw.get("ha")
    if isinstance(h, dict):
        token = env.get(str(h.get("token_env", "")), "")
        if not url_ok(h.get("url"), allow): log("home config: Home Assistant address refused (must be a private http(s) address)")
        elif not token: log("home config: environment variable %s is not set, Home Assistant off" % h.get("token_env"))
        else: ha = {"url": str(h["url"]).rstrip("/"), "token": token}

    services = {}
    for name, fields in SERVICE_SECRETS.items():
        s = (raw.get("services") or {}).get(name)
        if not isinstance(s, dict):
            continue
        if not url_ok(s.get("url"), allow):
            log("home config: %s address refused (must be a private http(s) address)" % name)
            continue
        out, missing = {"url": str(s["url"]).rstrip("/")}, None
        for field, key in fields.items():
            val = env.get(str(s.get(key, "")), "")
            if not val: missing = s.get(key) or key; break
            out[field] = val
        if missing:
            log("home config: environment variable %s is not set, %s off" % (missing, name))
            continue
        services[name] = out

    th = dict(DEFAULT_THRESHOLDS)
    for k, v in (raw.get("thresholds") or {}).items():
        if k in th and isinstance(v, (int, float)) and not isinstance(v, bool): th[k] = v
    roles = {str(k): str(v) for k, v in (raw.get("roles") or {}).items()}
    people = [str(x) for x in (raw.get("people") or [])]
    return {"ha": ha, "roles": roles, "people": people, "services": services, "thresholds": th, "internet_check": raw.get("internet_check") is not False}
