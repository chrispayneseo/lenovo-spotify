#!/usr/bin/env bash
# Fetches the football page's data sources from a desktop (the clock does the same on its own) and saves the raw answers, so the formats can be
# checked against what apps/clock-ui/index.html (fbParse) expects. Read-only; nothing is sent anywhere.
#   bash tools/football/probe.sh [team-id] [league] [news query]        defaults: 357 eng.1 "Leeds United"
# Output: ./football-probe/{results,fixtures,table,news}.{json,xml} and a short summary. The files hold public data only (no keys), but are not
# committed: tell Claude what the summary says, or paste the first lines of each file.
set -u
TEAM="${1:-357}"; LEAGUE="${2:-eng.1}"; Q="${3:-Leeds United}"
OUT="football-probe"; mkdir -p "$OUT"
UA="Mozilla/5.0 (Linux; Android 8.1) ClockDisplay"
Q_ENC="$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote_plus(sys.argv[1]))' "$Q")"
get() { local name="$1" url="$2"; printf '%-10s %s\n' "$name" "$url"; code=$(curl -sS -m 30 -A "$UA" -o "$OUT/$name" -w '%{http_code} %{size_download} bytes' "$url") || code="curl failed"; echo "           -> $code"; }
get results.json  "https://site.api.espn.com/apis/site/v2/sports/soccer/$LEAGUE/teams/$TEAM/schedule"
get fixtures.json "https://site.api.espn.com/apis/site/v2/sports/soccer/$LEAGUE/teams/$TEAM/schedule?fixture=true"
get table.json    "https://site.api.espn.com/apis/v2/sports/soccer/$LEAGUE/standings"
get news.xml      "https://news.google.com/rss/search?q=$Q_ENC&hl=en-GB&gl=GB&ceid=GB:en"
python3 - "$OUT" "$TEAM" <<'PY'
import json, sys, os, re
d, team = sys.argv[1], sys.argv[2]
def load(n):
    try: return json.load(open(os.path.join(d, n)))
    except Exception as e: print("  %-14s not JSON (%s)" % (n, str(e)[:60])); return None
for n in ("results.json", "fixtures.json"):
    j = load(n)
    if j:
        ev = j.get("events") or []
        print("  %-14s %d events; first: %s" % (n, len(ev), (ev[0].get("name") or ev[0].get("shortName") or "?") if ev else "-"))
        if ev:
            c = ev[0]["competitions"][0]; print("                 keys: %s | competitor keys: %s | status.type: %s" % (sorted(ev[0].keys())[:8], sorted(c["competitors"][0].keys()), c.get("status", {}).get("type", {}).get("state")))
j = load("table.json")
if j:
    try:
        e = j["children"][0]["standings"]["entries"]; print("  table.json     %d entries; stats names: %s" % (len(e), [s["name"] for s in e[0]["stats"]][:12]))
    except Exception as x: print("  table.json     unexpected shape:", x, sorted(j.keys()))
try:
    t = open(os.path.join(d, "news.xml")).read(); print("  news.xml       %d items" % len(re.findall(r"<item>", t)))
except Exception: pass
PY
echo "Saved in ./$OUT"
