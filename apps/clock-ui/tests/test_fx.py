#!/usr/bin/env python3
"""Headless-browser check of the weather animation (layers per weather code, on the clock, deck and weather pages, paused when not showing,
still under Reduce effects) and of the burn-in guard (the page moves up to 4 px every minute and stays within bounds).
    python3 apps/clock-ui/tests/test_fx.py
"""
import glob, os, sys
from playwright.sync_api import sync_playwright
UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
fails = []
def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok: fails.append(msg)
CASES = [(0, 'day', 'sun'), (0, 'night', 'moon stars'), (1, 'day', 'sun cloudsFew'), (2, 'night', 'moon stars clouds'), (3, 'day', 'overcast'), (45, 'day', 'overcast fog'),
         (53, 'day', 'overcast drizzle'), (57, 'day', 'overcast drizzle ice'), (61, 'day', 'overcast rain1'), (63, 'day', 'overcast rain2'), (65, 'day', 'overcast rain3'),
         (67, 'day', 'overcast rain2 ice'), (71, 'day', 'overcast snow1'), (73, 'day', 'overcast snow2'), (75, 'day', 'overcast snow3'), (80, 'day', 'overcast rain1'), (82, 'day', 'overcast rain3'),
         (95, 'day', 'overcast rain2 flash'), (99, 'day', 'overcast rain3 ice flash'), (77, 'day', 'overcast snow1'), (86, 'day', 'overcast snow3')]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []
    def load(q, init=""):
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
        if init: pg.add_init_script(init)
        pg.goto("file://" + UI + "/index.html?" + q); pg.wait_for_timeout(500); return pg
    for code, look, want in CASES:
        pg = load("page=clock&frozen=1&theme=%s&time=%s&code=%d" % (look, "10:00:00" if look == 'day' else "23:00:00", code))
        got = pg.evaluate("document.querySelector('#p0 > .wxfx').getAttribute('data-k')")
        check(got == want, "code %d %s: layers '%s'" % (code, look, got))
        pg.close()
    pg = load("page=clock&frozen=1&theme=day&time=10:00:00&code=63")
    check(all(pg.evaluate("!!document.querySelector('#%s > .wxfx')" % i) for i in ('p0', 'pd', 'p3')), "the clock, deck and weather pages each carry the animation")
    check(pg.evaluate("document.querySelectorAll('#p0 > .wxfx .rn').length") == 34, "rain2 draws 34 streaks")
    check(pg.evaluate("document.querySelector('#p0 > .wxfx').className.indexOf('paused') < 0") and pg.evaluate("document.querySelector('#pd > .wxfx').className.indexOf('paused') >= 0"), "only the page showing is animated, the others are paused")
    pg.evaluate("window.__weather(Object.assign({}, (function(){return {at: Date.now(), code: 3, day: true, t: 10, feels: 9, wind: 30, dir: 'W', place: '', rain: {state: 'none'}, hours: [], sun: null, days: [{date: '2026-10-01', code: 3, hi: 11, lo: 5, rain: 0}]}})()))")
    pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelector('#p0 > .wxfx').getAttribute('data-k')") == 'overcast gust', "wind of 30 mph adds the gust lines")
    pg.evaluate("window.__weather({at: Date.now() - 4 * 3600 * 1000, code: 3, day: true, t: 10, days: [{date: '2026-10-01', code: 3, hi: 1, lo: 0, rain: 0}]})"); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelector('#p0 > .wxfx').getAttribute('data-k')") == '', "stale weather shows no animation")
    pg.close()
    pg = load("page=clock&frozen=1&theme=day&time=10:00:00&code=65&fx=lite")
    check(pg.evaluate("getComputedStyle(document.querySelector('#p0 > .wxfx .rn')).display") == 'none' and pg.evaluate("getComputedStyle(document.querySelector('#p0 > .wxfx .cl')).animationName") == 'none', "Reduce effects: no falling drops and the clouds stand still")
    pg.close()
    # ---- the moon shows the phase it has in the sky ----
    pg = load("page=clock&frozen=1&theme=night&time=23:00:00&code=0")
    ph = lambda iso: pg.evaluate("iso => window.__moon.phase(Date.parse(iso))", iso)
    check(min(ph("2024-01-11T11:57:00Z"), 1 - ph("2024-01-11T11:57:00Z")) < 0.03, "the 11 Jan 2024 new moon comes out as phase ~0 (%.3f)" % ph("2024-01-11T11:57:00Z"))
    check(abs(ph("2024-01-25T17:54:00Z") - 0.5) < 0.03, "the 25 Jan 2024 full moon comes out as phase ~0.5 (%.3f)" % ph("2024-01-25T17:54:00Z"))
    check(abs(ph("2024-01-18T03:53:00Z") - 0.25) < 0.04 and abs(ph("2024-02-02T23:18:00Z") - 0.75) < 0.04, "first and last quarter come out near 0.25 and 0.75")
    mp = lambda p: pg.evaluate("p => window.__moon.path(p)", p)
    check(mp(0.25) == "M0,-30A30,30 0 0 1 0,30A0.00,30 0 0 0 0,-30Z", "first quarter: the right half, a straight edge")
    check(mp(0.75).startswith("M0,-30A30,30 0 0 0 0,30A0.00,30 "), "last quarter: the left half")
    check(mp(0.125).startswith("M0,-30A30,30 0 0 1 0,30A21.21,30 0 0 0") and mp(0.375).endswith("0 0 1 0,-30Z") and mp(0.875).startswith("M0,-30A30,30 0 0 0 0,30A21.21,30 0 0 1"), "waxing crescent on the right, waxing gibbous bulging left, waning crescent on the left")
    for q, lit in ((0.0, False), (0.5, True)):
        pg2 = load("page=clock&frozen=1&theme=night&time=23:00:00&code=0&moon=%s" % q)
        has = pg2.evaluate("document.querySelectorAll('#p0 > .wxfx svg.moon path').length")
        check((has == 1) == lit, "moon=%s: %s" % (q, "lit part drawn" if lit else "new moon: no lit part, only the faint disc")); pg2.close()
    pg.close()
    # ---- burn-in guard ----
    pg = load("page=clock&theme=day&time=10:00:00&code=0", init="window.__t = 1790000000000; Date.now = () => window.__t;")
    seen = set()
    for i in range(10):
        pg.evaluate("window.__t += 60000"); pg.wait_for_timeout(1250)
        seen.add(tuple(pg.evaluate("[getComputedStyle(document.getElementById('track')).left, getComputedStyle(document.getElementById('track')).top]")))
    vals = [int(float(v[:-2])) for t in seen for v in t]
    check(len(seen) >= 6 and all(abs(v) <= 4 for v in vals) and max(abs(v) for v in vals) >= 3, "every minute the page moves by at most 4 px (and at least 3 px at the far points) along a loop (%d positions)" % len(seen))
    check(pg.evaluate("Math.round(document.getElementById('p0').getBoundingClientRect().width)") == 800, "pages keep their size")
    pg.close()
    check(not errs, "no page errors %s" % errs)
print("RESULT: " + ("all checks passed" if not fails else "%d FAILED" % len(fails)))
sys.exit(1 if fails else 0)
