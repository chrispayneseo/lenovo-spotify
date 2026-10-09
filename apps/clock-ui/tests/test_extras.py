#!/usr/bin/env python3
"""Headless-browser check of: UV / air quality / pollen view on the weather page, the sunrise/sunset text after the date,
and match-day mode (a live match brings the football page up when idle, a goal shows a banner).
    python3 apps/clock-ui/tests/test_extras.py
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
def wx(**kw):
    d = {"at": NOW, "place": "Leeds", "t": 12, "feels": 10, "code": 1, "day": True, "wind": 8, "dir": "SW", "uv": 6.4,
         "days": [{"date": time.strftime("%Y-%m-%d"), "code": 1, "hi": 14, "lo": 6, "rain": 10, "uv": 7.2}] * 8,
         "sun": {"rise": "00:01", "set": "23:59"}, "hours": [{"h": (9 + i) % 24, "t": 12, "p": 10} for i in range(12)], "rain": {"state": "none"},
         "air": {"aqi": 32, "pm25": 8, "pm10": 12, "pollen": {"grass": 74, "birch": 3}}}
    d.update(kw); return d
def team(i, n, a): return {"id": str(i), "displayName": n, "shortDisplayName": n, "abbreviation": a}
def raw(hs, as_):
    t = time.gmtime(NOW / 1000)
    c = [{"homeAway": "home", "team": team(357, "Leeds United", "LEE"), "score": {"value": hs, "displayValue": str(hs)}}, {"homeAway": "away", "team": team(359, "Arsenal", "ARS"), "score": {"value": as_, "displayValue": str(as_)}}]
    e = {"id": "9", "date": time.strftime("%Y-%m-%dT%H:%MZ", t), "competitions": [{"id": "9", "competitors": c, "status": {"type": {"state": "in", "completed": False, "shortDetail": "63'"}, "displayClock": "63'"}}], "league": {"name": "Premier League"}}
    return {"at": int(time.time() * 1000), "cfg": {"team": "357", "league": "eng.1", "name": "Leeds United"}, "sched": json.dumps({"team": {"id": "357"}, "events": [e]}), "fixt": "{}", "table": "{}", "news": ""}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []
    def load(q):
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto("file://" + UI + "/index.html?" + q); pg.wait_for_timeout(400); return pg
    pg = load("theme=day&frozen=1&fbnone=1")
    pg.evaluate("o => window.__weather(o)", wx()); pg.wait_for_timeout(100)
    check("sunset 23:59" in pg.evaluate("document.getElementById('date').innerText"), "clock page: date line ends with the next sun event")
    pg.evaluate("o => window.__weather(o)", wx(sun={"rise": "23:58", "set": "23:59"})); pg.wait_for_timeout(50)
    check("sunrise 23:58" in pg.evaluate("document.getElementById('date').innerText") or "sunset 23:59" in pg.evaluate("document.getElementById('date').innerText"), "sun line follows the time of day")
    pg.evaluate("o => window.__weather(o)", wx()); pg.wait_for_timeout(50)
    pg.click("#whl span[data-v=air]") if False else pg.evaluate("document.querySelector('#whl span[data-v=air]').click()")
    pg.wait_for_timeout(100)
    t = pg.evaluate("document.getElementById('wair').innerText")
    check("UV" in t and "6" in t and "High" in t and "peaks 7" in t, "air view: UV with level and today's peak (%r)" % t)
    check("32" in t and "Fair" in t and "PM2.5 8" in t, "air view: air quality index, level and PM2.5")
    check("74" in t and "High" in t and "grass" in t, "air view: pollen shows the strongest type")
    check(pg.evaluate("getComputedStyle(document.getElementById('wair')).display") == "block" and pg.evaluate("getComputedStyle(document.getElementById('wchart')).display") == "none", "air view replaces the hourly chart")
    pg.evaluate("document.querySelector('#whl span[data-v=hours]').click()"); pg.wait_for_timeout(50)
    check(pg.evaluate("getComputedStyle(document.getElementById('wchart')).display") != "none", "tab back to the hours chart")
    pg.evaluate("o => window.__weather(o)", wx(air=None, uv=None)); pg.wait_for_timeout(50)
    pg.evaluate("delete window.__x")
    pg.evaluate("o => { delete o.air; delete o.uv; window.__weather(o); }", wx()); pg.evaluate("document.querySelector('#whl span[data-v=air]').click()")
    t = pg.evaluate("document.getElementById('wair').innerText")
    check(t.count("no data") == 3, "air view: all three rows say 'no data' when the fetch failed (%r)" % t)
    pg.evaluate("o => window.__weather(o)", wx(air={"aqi": 10, "pollen": {}})); t = pg.evaluate("document.getElementById('wair').innerText")
    check("none in the air" in t, "air view: empty pollen reads as none")
    pg.close()
    # match-day mode
    pg = load("theme=day&frozen=1&fbnone=1&playing=0")
    pg.evaluate("o => window.__football(o)", raw(0, 0)); pg.wait_for_timeout(100)
    check(not pg.evaluate("document.getElementById('track').style.transform").endswith("-4800px)"), "match day: not touched for under a minute: stays where it is")
    pg.evaluate("window.__idle()"); pg.evaluate("o => window.__football(o)", raw(0, 0)); pg.wait_for_timeout(100)
    tr = pg.evaluate("document.getElementById('track').style.transform")
    check("-" in tr and pg.evaluate("document.querySelector('#fbhero.live') !== null"), "match day: idle + live match shows the football page (%s)" % tr)
    check(pg.evaluate("getComputedStyle(document.getElementById('goalbn')).display") == "none", "no goal banner without a score change")
    pg.evaluate("o => window.__football(o)", raw(1, 0)); pg.wait_for_timeout(100)
    check(pg.evaluate("getComputedStyle(document.getElementById('goalbn')).display") == "block" and "GOAL" in pg.evaluate("document.getElementById('goalbn').innerText"), "goal banner appears when the score goes up")
    check(not errs, "no page errors %s" % errs)
    b.close()
print("\n%d failed" % len(fails) if fails else "\nall ok"); sys.exit(1 if fails else 0)
