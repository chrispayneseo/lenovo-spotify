#!/usr/bin/env python3
"""Headless-browser check of the bin-day colon: brown/black dots while a collection is due (14:00 the day before until 08:30 on the day), on every clock face.
    python3 apps/clock-ui/tests/test_bins.py
"""
import glob, os, sys
from playwright.sync_api import sync_playwright
UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
fails = []
def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok: fails.append(msg)
OUT = os.path.join(UI, "preview")
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []
    def load(q):
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto("file://" + UI + "/index.html?frozen=1&fbnone=1&" + q); pg.wait_for_timeout(400); return pg
    attr = lambda pg: pg.evaluate("document.documentElement.getAttribute('data-bin')")
    # the window, from a pushed schedule (the preview date is 2026-10-01)
    for t, sched, want, why in [("14:00", "2026-10-02:recycling", "recycling", "14:00 the day before: on"), ("13:59", "2026-10-02:recycling", None, "13:59 the day before: off"),
                                ("08:29", "2026-10-01:household", "household", "08:29 on the day: on"), ("08:30", "2026-10-01:household", None, "08:30 on the day: off"),
                                ("23:00", "2026-10-02:household,2026-10-09:recycling", "household", "late evening before: on"), ("12:00", "2026-10-09:recycling", None, "a week away: off")]:
        pg = load("theme=day&time=%s&bins=%s" % (t, sched)); check(attr(pg) == want, why + " (%s)" % attr(pg)); pg.close()
    pg = load("theme=day&time=12:00&bins=2026-10-09:recycling")
    pg.evaluate("window.__bins({off:true})"); pg.wait_for_timeout(50); check(attr(pg) is None, "the Dell answering 'off' clears it"); pg.close()
    # colours on each face
    def rgb(pg, sel): return pg.evaluate("s => getComputedStyle(document.querySelector(s)).backgroundColor", sel)
    pg = load("theme=day&bin=recycling"); check(rgb(pg, ".colon i") == "rgb(139, 90, 43)", "flip face: brown dots (%s)" % rgb(pg, ".colon i")); pg.screenshot(path=OUT + "/bins-recycling-flip.png"); pg.close()
    pg = load("theme=night&bin=household"); check(rgb(pg, ".colon i") == "rgb(0, 0, 0)", "flip face, night: black dots (%s)" % rgb(pg, ".colon i")); pg.screenshot(path=OUT + "/bins-household-night.png"); pg.close()
    pg = load("theme=day&bin=recycling"); pg.evaluate("document.documentElement.setAttribute('data-face','light')"); pg.wait_for_timeout(100)
    col = pg.evaluate("getComputedStyle(document.getElementById('ltc')).webkitTextFillColor"); check(col == "rgb(139, 90, 43)", "light face: brown colon (%s)" % col); pg.screenshot(path=OUT + "/bins-recycling-light.png"); pg.close()
    pg = load("theme=night&bin=household"); pg.evaluate("document.documentElement.setAttribute('data-face','ring')"); pg.wait_for_timeout(100)
    col = pg.evaluate("getComputedStyle(document.getElementById('rgc')).webkitTextFillColor"); check(col == "rgb(0, 0, 0)", "ring face: black colon (%s)" % col); pg.screenshot(path=OUT + "/bins-household-ring.png")
    check(pg.evaluate("document.getElementById('rgt').textContent") != "" and ":" in pg.evaluate("document.getElementById('rgt').textContent"), "ring face still shows hh:mm"); pg.close()
    pg = load("theme=day"); check(attr(pg) is None, "no schedule: colon normal"); pg.close()
    check(not errs, "no page errors %s" % errs)
    b.close()
print("FAILED %d" % len(fails) if fails else "all ok"); sys.exit(1 if fails else 0)
