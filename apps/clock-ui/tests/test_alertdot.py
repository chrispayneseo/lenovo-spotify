#!/usr/bin/env python3
"""Headless-browser checks of the alert dot on the clock face (top left): it follows the Status answer, stays quiet when all is well,
never flaps on one failed fetch, turns red when the Dell has been silent for 10 minutes, opens the Status page when tapped,
and never overlaps the clock, date, weather, chip or mic on any face/theme.
    python3 apps/clock-ui/tests/test_alertdot.py"""
import glob, json, os, sys
from playwright.sync_api import sync_playwright
UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(UI, "preview")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
fails = []
def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok: fails.append(msg)
T0 = 1790000000000
INIT = "window.__t = %d; Date.now = () => window.__t;" % T0
BASE = "frozen=1&fbnone=1&playing=0&play=off&time=10:00:00&page=clock&"
def st(overall): return {"t": 1, "lights": [], "overall": overall, "home": {"unknown": True}, "broadband": None, "dell": {}, "clock": None}
DAY_WARN, DAY_BAD = "rgb(201, 106, 0)", "rgb(198, 40, 40)"

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []
    def load(q):
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script(INIT)
        pg.goto("file://" + UI + "/index.html?" + BASE + ("theme=day&" if "theme=" not in q else "") + q); pg.wait_for_timeout(400); return pg
    call = lambda pg, fn, o=None: pg.evaluate("([f, o]) => window[f](o)", [fn, o])
    tick = lambda pg: pg.evaluate("window.__alertTick()")
    vis = lambda pg: pg.evaluate("getComputedStyle(document.getElementById('alertdot')).display !== 'none'")
    bg = lambda pg: pg.evaluate("getComputedStyle(document.querySelector('#alertdot i')).backgroundColor")
    def up(pg, overall=None):
        call(pg, "__homeStatus", {"exists": True, "media": False, "status": True})
        if overall: call(pg, "__homeStatus", st(overall))
        pg.wait_for_timeout(60)

    pg = load("")
    check(not vis(pg), "no dot when the home pages are not set up")
    up(pg); tick(pg)
    check(not vis(pg), "pages announced but nothing wrong known yet: no dot")
    up(pg, "ok"); check(not vis(pg), "all ok: no dot")
    up(pg, "warn"); check(vis(pg) and bg(pg) == DAY_WARN, "warn answer: amber dot (%s)" % bg(pg))
    up(pg, "bad"); check(vis(pg) and bg(pg) == DAY_BAD, "bad answer: red dot (%s)" % bg(pg))
    call(pg, "__homeStatus", {"off": True}); pg.wait_for_timeout(60)
    check(not vis(pg), "the Dell turning the pages off clears the dot"); pg.close()

    pg = load(""); up(pg, "ok")
    call(pg, "__homeStatus", {"down": True}); tick(pg)
    check(not vis(pg), "one failed fetch after an ok answer: still no dot")
    up(pg, "warn"); call(pg, "__homeStatus", {"down": True}); tick(pg)
    check(vis(pg) and bg(pg) == DAY_WARN, "one failed fetch after a warn answer: still amber, not changed"); pg.close()

    pg = load(""); up(pg, "ok")
    pg.evaluate("window.__t += 9*60000 + 59000"); tick(pg)
    check(not vis(pg), "9 min 59 s without an answer: still quiet")
    pg.evaluate("window.__t += 1000"); tick(pg)
    check(vis(pg) and bg(pg) == DAY_BAD, "10 minutes without an answer: red (Dell unreachable)")
    pg.evaluate("window.__t += 60000"); tick(pg)
    check(vis(pg) and bg(pg) == DAY_BAD, "11 minutes old 'ok' never counts as green")
    call(pg, "__homeStatus", st("ok")); pg.wait_for_timeout(60)
    check(not vis(pg), "a fresh ok clears it"); pg.close()

    pg = load(""); up(pg)
    pg.evaluate("window.__t += 10*60000"); tick(pg)
    check(vis(pg) and bg(pg) == DAY_BAD, "pages announced but never answered for 10 minutes: red"); pg.close()

    pg = load(""); up(pg, "warn")
    pg.evaluate("document.getElementById('alertdot').click()"); pg.wait_for_timeout(500)
    state = pg.evaluate("""() => { const ids = Array.from(document.querySelectorAll('#track > .page')).filter(e => getComputedStyle(e).display !== 'none').map(e => e.id);
        const on = Array.from(document.getElementById('dots').children).findIndex(e => e.className === 'on'); return {ids: ids, on: on}; }""")
    check(state["ids"][state["on"]] == "pst", "tapping the dot opens the Status page (%s)" % state); pg.close()

    # geometry: the dot never touches anything else, on every face and theme
    for face in ("flip", "light", "ring"):
        for th, tint in (("day", ""), ("night", ""), ("night", "&tint=amber")):
            pg = load("face=%s&theme=%s%s" % (face, th, tint)); up(pg, "bad")
            r = pg.evaluate("""() => { const q = s => document.querySelector(s), box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
                const d = box(q('#alertdot i')), others = ['#date', '#micbtn', '#wxl', '#wxt', '#fbchip', '#hh', '#mm', '#lt', '#rgsvg', '#wakedot'], hit = [];
                for (const s of others) { const e = q(s); if (!e || getComputedStyle(e).display === 'none' || getComputedStyle(e).visibility === 'hidden') continue;
                    const o = box(e); if (o[2] - o[0] < 1 || o[3] - o[1] < 1) continue;
                    if (d[0] < o[2] && d[2] > o[0] && d[1] < o[3] && d[3] > o[1]) hit.push(s); }
                return {d: d, hit: hit, shown: getComputedStyle(q('#alertdot')).display !== 'none'}; }""")
            check(r["shown"] and r["hit"] == [] and 0 <= r["d"][0] and r["d"][2] <= 800 and 0 <= r["d"][1] and r["d"][3] <= 480, "%s face, %s%s: dot clear of the clock, date, weather, chip and mic %s" % (face, th, tint, r["hit"]))
            if (face, th, tint) in (("flip", "day", ""), ("light", "night", ""), ("ring", "night", "&tint=amber")): pg.screenshot(path=OUT + "/alertdot-%s-%s%s.png" % (face, th, "-amber" if tint else ""))
            pg.close()
    pg = load("theme=night&tint=amber"); up(pg, "warn"); w = pg.evaluate("getComputedStyle(document.querySelector('#alertdot i')).boxShadow")
    up(pg, "bad"); bd = pg.evaluate("getComputedStyle(document.querySelector('#alertdot i')).boxShadow")
    check(w == "none" and bd != "none", "amber theme: bad has a halo, warn does not (so they differ without colour) [warn=%s bad=%s]" % (w, bd)); pg.close()
    check(errs == [], "no page errors %s" % errs[:2])
    b.close()
print("\nALL OK" if not fails else "\nFAILED: %d" % len(fails))
sys.exit(1 if fails else 0)
