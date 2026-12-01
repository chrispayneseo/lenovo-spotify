#!/usr/bin/env python3
"""Try the bus service ONCE from the Dell and print a safe summary (nothing secret): use it to find the right URL and login style.

  python3 tools/voice/buses_probe.py --env ~/work/clock-voice/env [ATCO code] [--detail]

  --detail  also print, for each service in a JSON reply, the raw timing fields (line, aimed, expected, best estimate, source, cancellation),
            so the rule that decides "live" can be checked against what the service really sends (no secrets in those fields).

Reads BUSES_* from the env file (see buses.py), sends one request for the first stop (or the code you give), and prints: the HTTP status or the
kind of failure, the reply's type and size, the first services if it understood the reply, or the start of the reply if it did not. Every secret
from the env file (key, password, query-string credentials, the URL itself) is replaced by *** in anything printed, so the output is safe to paste.
It uses one request of your daily allowance; it does not touch the counter file.
"""
import os, sys, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buses as B


def secrets_of(env):
    out = set()
    for k in ("BUSES_URL", "BUSES_PASS", "BUSES_APIKEY", "BUSES_USER", "BUSES_QUERY", "BUSES_APP_ID", "BUSES_APP_KEY"):
        v = str(env.get(k, "")).strip()
        if len(v) >= 4: out.add(v)
    for part in str(env.get("BUSES_QUERY", "")).replace("?", "&").split("&"):         # each value in app_id=...&app_key=...
        _, _, val = part.partition("=")
        if len(val.strip()) >= 4: out.add(val.strip())
    return sorted(out, key=len, reverse=True)


def mask(text, secrets):
    for s in secrets: text = text.replace(s, "***")
    return text


def main(argv, fetch=None):
    env = dict(os.environ)
    if "--env" in argv: env.update(B_read_env(argv[argv.index("--env") + 1]))
    secrets = secrets_of(env)
    msgs = []
    bus = B.from_env(env, log=msgs.append)
    if bus is None:
        print(mask("; ".join(msgs) or "BUSES_* not set", secrets)); return 1
    codes = [a for a in argv[1:] if not a.startswith("--") and not os.path.exists(os.path.expanduser(a)) and a != argv[argv.index("--env") + 1 if "--env" in argv else 0]]
    if fetch is not None: bus.fetch = fetch                      # tests only
    atco = codes[0] if codes else bus.stops[0][1]
    print("asking for stop %s ..." % atco)
    t = time.time()
    try:
        url, req = bus.call(atco, t)
        body = bus.fetch(url, req, bus.headers)
    except urllib.error.HTTPError as e:
        extra = ""
        try: extra = mask(e.read(300).decode("utf-8", "replace"), secrets)
        except Exception: pass
        print("HTTP %d %s" % (e.code, mask(str(e.reason), secrets))); print("reply starts: " + (extra or "(empty)")); return 2
    except Exception as e:
        print("failed: %s (%s)" % (type(e).__name__, mask(str(e), secrets)[:200])); return 2
    print("reply: %d bytes" % len(body))
    try:
        name, svc = bus.parse(body, t)
    except ValueError as e:
        print("could not read it as %s (%s). It starts: %s" % (bus.fmt.upper(), e, mask(body[:400].decode("utf-8", "replace"), secrets))); return 3
    print("understood: stop name %r, %d services" % (name, len(svc)))
    if "--detail" in argv and bus.fmt == "json":
        try:
            import json as _json
            d = _json.loads(body.decode("utf-8", "replace"))
            deps = d.get("departures", {})
            items = [x for v in deps.values() if isinstance(v, list) for x in v] if isinstance(deps, dict) else deps
            print("raw fields of the first %d departures:" % min(8, len(items)))
            for it in items[:8]:
                st = it.get("status") if isinstance(it.get("status"), dict) else {}
                print("  line=%s aimed=%s expected=%s best=%s source=%r cancelled=%s" % (it.get("line_name"), it.get("aimed_departure_time"), it.get("expected_departure_time"),
                      it.get("best_departure_estimate"), mask(str(it.get("source")), secrets), (st.get("cancellation") or {}).get("value")))
        except Exception as e:
            print("(could not show the raw fields: %s)" % type(e).__name__)
    for s in svc[:4]:
        print("  %-4s %-28s %s %s" % (s["line"], s["to"][:28], s["at"], ("live in %d min" % s["min"]) if s["live"] else "timetable"))
    if svc and not any(s["live"] for s in svc): print("note: none of these is live (timetable times only: the area may have no real-time feed)")
    return 0


def B_read_env(path):
    env = {}
    for line in open(os.path.expanduser(path), encoding="utf-8", errors="replace"):
        line = line.strip()
        if line.startswith("BUSES_") and "=" in line:
            k, v = line.split("=", 1); env[k.strip()] = v.strip()
    return env


if __name__ == "__main__":
    sys.exit(main(sys.argv))
