#!/usr/bin/env python3
"""Headless-browser check of the football page: the page parses the shell's RAW answers (ESPN-shaped results / fixtures / table JSON and a
Google News RSS; the shapes here are from ESPN's public API as documented by third parties, NOT yet checked against the live service: see
tools/football/probe.sh), shows Match / Results / Table / News, a live score chip on the clock page, and copes with missing or broken data.
    python3 apps/clock-ui/tests/test_football.py
"""
import glob, json, os, sys, time
from playwright.sync_api import sync_playwright
UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
fails = []
def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok: fails.append(msg)
NOW = int(time.time() * 1000)
def iso(days, h=15):
    t = time.gmtime(NOW / 1000 + days * 86400); return "%04d-%02d-%02dT%02d:00Z" % (t.tm_year, t.tm_mon, t.tm_mday, h)
def team(i, n, a, s=None): return {"id": str(i), "displayName": n, "shortDisplayName": s or n, "abbreviation": a}
def ev(i, days, home, away, hs, as_, state, extra=None, scorefmt="obj"):
    def sc(v):
        if v is None: return None
        return {"value": v, "displayValue": str(v)} if scorefmt == "obj" else str(v)
    c = [{"homeAway": "home", "team": home, "score": sc(hs)}, {"homeAway": "away", "team": away, "score": sc(as_)}]
    c = [{k: v for k, v in x.items() if v is not None} for x in c]
    st = {"type": {"state": state, "completed": state == "post", "shortDetail": "FT" if state == "post" else ("63'" if state == "in" else "15:00")}, "displayClock": "63'" if state == "in" else "0'"}
    comp = {"id": str(i), "competitors": c, "status": st, "venue": {"fullName": "Elland Road"}}
    e = {"id": str(i), "date": iso(days), "competitions": [comp], "league": {"name": "Premier League"}}
    if extra: e.update(extra)
    return e
LU, ARS, BUR, TOT = team(357, "Leeds United", "LEE", "Leeds"), team(359, "Arsenal", "ARS"), team(379, "Burnley", "BUR"), team(367, "Tottenham Hotspur", "TOT", "Spurs")
SCHED = json.dumps({"team": {"id": "357"}, "events": [ev(1, -14, LU, TOT, 2, 1, "post"), ev(2, -7, BUR, LU, 0, 0, "post", scorefmt="str"), ev(3, -3, ARS, LU, 3, 1, "post")]})
FIXT = json.dumps({"events": [ev(4, 4, LU, BUR, None, None, "pre"), ev(5, 11, TOT, LU, None, None, "pre"), ev(6, 18, LU, ARS, None, None, "pre")]})
def entry(i, n, rank, pts):
    return {"team": team(i, n, n[:3].upper()), "stats": [{"name": "rank", "value": rank}, {"name": "gamesPlayed", "value": 9}, {"name": "wins", "value": 5}, {"name": "ties", "value": 2}, {"name": "losses", "value": 2}, {"name": "pointDifferential", "value": 10 - rank}, {"name": "points", "value": pts}]}
TABLE = json.dumps({"children": [{"standings": {"entries": [entry(357, "Leeds United", 6, 17)] + [entry(900 + k, "Club %d" % k, k, 30 - 2 * k) for k in (1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12)]}}]})
RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Farke on the Arsenal game - BBC Sport</title><link>https://example.com/1</link><pubDate>%s</pubDate><source url="https://bbc.co.uk">BBC Sport</source></item>
<item><title>Leeds sign winger - Yorkshire Evening Post</title><pubDate>%s</pubDate><source url="https://ypost">Yorkshire Evening Post</source></item></channel></rss>""" % (time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(NOW / 1000 - 7200)), time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(NOW / 1000 - 90000)))
RAW = {"at": NOW, "cfg": {"team": "357", "league": "eng.1", "name": "Leeds United"}, "sched": SCHED, "fixt": FIXT, "table": TABLE, "news": RSS}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []; asked = []
    def load(q="page=football&theme=day&frozen=1&fbnone=1", init=""):
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
        if init: pg.add_init_script(init)
        pg.on("request", lambda r: asked.append(r.url) if r.url.startswith("http") else None)
        pg.goto("file://" + UI + "/index.html?" + q); pg.wait_for_timeout(400); return pg
    body = lambda pg: pg.evaluate("document.getElementById('fbbody').innerText")
    pg = load()
    check("Waiting for football data" in body(pg), "no data yet: says so")
    pg.evaluate("o => window.__football(o)", RAW); pg.wait_for_timeout(100)
    t = body(pg)
    check("NEXT MATCH" in t.upper() and "Burnley" in t and "Leeds" in t and "Elland Road" in t, "Match tab: the next fixture is the hero card")
    check("Tottenham" in t or "Spurs" in t, "Match tab: the match after next is listed")
    check(pg.evaluate("!!document.querySelector('#fbbody .w.L')"), "Match tab: the last result is shown with its L chip")
    pg.wait_for_timeout(300)
    check(len(asked) >= 1 and all(x.startswith('https://a.espncdn.com/i/teamlogos/soccer/500/') for x in asked), "badges: with no logo in the data, ESPN's standard badge address for the team id is used (%s)" % asked[:1])
    check(pg.evaluate("document.querySelectorAll('#fbbody .bd.nfb.no').length") >= 1 and pg.evaluate("getComputedStyle(document.querySelector('#fbbody .bd.nfb.no')).display") == 'none', "badges: a badge that fails to load disappears and leaves no gap (the test blocks every picture)")
    check(pg.evaluate("document.querySelectorAll('#fbhero .bd.no b').length") == 2 and pg.evaluate("getComputedStyle(document.querySelector('#fbhero .bd.no b')).visibility") == 'visible', "badges: on the big card the club's letters stay when the picture fails")
    del asked[:]
    pg.evaluate("window.__football({at: Date.now(), cfg: {team: '357'}, sched: JSON.stringify({events: []}), fixt: JSON.stringify({events: [{id: '9', date: new Date(Date.now() + 86400000).toISOString(), competitions: [{competitors: [{homeAway: 'home', team: {id: '357', displayName: 'Leeds United', abbreviation: 'LEE', logo: 'https://example.com/lufc.png'}}, {homeAway: 'away', team: {id: '1', displayName: 'Foe', abbreviation: 'FOE', logos: [{href: 'http://insecure.example/x.png'}]}}], status: {type: {state: 'pre'}}}]}]}), table: '{}', news: ''})")
    pg.wait_for_timeout(200)
    check(sorted(asked) == ['https://a.espncdn.com/i/teamlogos/soccer/500/1.png', 'https://example.com/lufc.png'], "badges: the data's own https logo is used; an insecure link is ignored in favour of the standard address (%s)" % asked)
    pg.evaluate("o => window.__football(o)", RAW); pg.click("[data-tab=match]")
    pg.click("[data-tab=results]"); pg.wait_for_timeout(100); t = body(pg)
    check(t.count("-") >= 3 and "Arsenal" in t and "Burnley" in t and "Spurs" in t, "Results tab: three results with scores (score as object or as string)")
    check(pg.evaluate("[...document.querySelectorAll('#fbbody .w')].map(e => e.textContent).join('')") == "LDW", "newest first, with W/D/L from Leeds' side (away loss, away draw, home win)")
    pg.click("[data-tab=table]"); pg.wait_for_timeout(100); t = body(pg)
    check("Leeds United" in t and pg.evaluate("document.querySelectorAll('#fbbody .fbrow.tb.me').length") == 1 and "17" in t, "Table tab: Leeds highlighted with their points")
    check(pg.evaluate("document.querySelectorAll('#fbbody .fbrow.tb').length") == 8, "Table tab: seven rows around Leeds plus the header")
    pg.click("[data-tab=news]"); pg.wait_for_timeout(100); t = body(pg)
    check("Farke on the Arsenal game" in t and "BBC Sport" in t and "Yorkshire Evening Post" in t and " - BBC Sport" not in t, "News tab: headlines with the source split off the title")
    check("2 h ago" in t, "News tab: age of the first story")
    # live match
    live = json.loads(json.dumps(RAW)); live["fixt"] = json.dumps({"events": [ev(4, 0, LU, BUR, 2, 1, "in"), ev(5, 11, TOT, LU, None, None, "pre")]})
    pg.evaluate("o => window.__football(o)", live); pg.click("[data-tab=match]"); pg.wait_for_timeout(100); t = body(pg)
    check("LIVE" in t and "63'" in t and "2 - 1" in t, "a live match: LIVE, the minute and the score lead the Match tab")
    pg.evaluate("window.showPageForTest && 0"); pg.close()
    pg = load("page=clock&theme=day&frozen=1&fbnone=1"); pg.evaluate("o => window.__football(o)", live); pg.wait_for_timeout(100)
    check(pg.evaluate("document.getElementById('fbchip').className") == 'on' and "LEE 2-1 BUR" in pg.evaluate("document.getElementById('fbchip').textContent"), "a live match puts a score chip on the clock page")
    pg.evaluate("o => window.__football(o)", RAW); pg.wait_for_timeout(100)
    check(pg.evaluate("document.getElementById('fbchip').className") == '', "no chip when nothing is live")
    pg.close()
    # broken data must not break the page
    for name, bad in (("html instead of json", {"at": NOW, "sched": "<html>nope</html>", "fixt": "", "table": "{}", "news": "not xml"}), ("empty object", {}), ("events without competitors", {"at": NOW, "sched": json.dumps({"events": [{"id": "1", "date": iso(1)}]}), "fixt": "{}", "table": "[]", "news": ""})):
        pg = load(); pg.evaluate("o => window.__football(o)", bad); pg.wait_for_timeout(100)
        check("football data" in body(pg) or "No " in body(pg), "bad data (%s): the page says there is nothing, no crash" % name); pg.close()
    # position among the pages
    pg = load("page=clock&theme=day&frozen=1&fbnone=1&playing=0&play=off"); pg.evaluate("window.__state({idle: true})"); pg.wait_for_timeout(1300)
    check(pg.evaluate("document.querySelectorAll('#dots i').length") == 5, "five dots with nothing playing and no Mac: clock, agenda, weather, podcasts, football")
    pg.close()
    check(not errs, "no page errors %s" % errs)
print("RESULT: " + ("all checks passed" if not fails else "%d FAILED" % len(fails)))
sys.exit(1 if fails else 0)
