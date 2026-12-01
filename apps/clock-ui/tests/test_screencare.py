#!/usr/bin/env python3
"""Headless-browser checks of the screen-care rules (the panel keeps a faint trace of what it showed for hours):
 1. the clock stops resting on the Stream Deck after 10 minutes without a touch and goes back to the clock page;
 2. (the stronger burn-in guard is checked in test_fx.py);
 3. a 3-minute white/black wipe once a night from 04:00, never while music plays or someone has just touched the clock, a touch ends it.
    python3 apps/clock-ui/tests/test_screencare.py"""
import glob, os, sys
from playwright.sync_api import sync_playwright
UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
fails = []
def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok: fails.append(msg)
T0 = 1790000000000
INIT = "window.__t = %d; Date.now = () => window.__t;" % T0
MIN = 60000

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []
    def load(q):
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script(INIT)
        pg.goto("file://" + UI + "/index.html?fbnone=1&theme=day&" + q); pg.wait_for_timeout(500); return pg
    adv = lambda pg, ms: (pg.evaluate("ms => { window.__t += ms; }", ms), pg.wait_for_timeout(1300))
    touch = lambda pg: pg.evaluate("window.dispatchEvent(new Event('pointerdown'))")
    on_page = lambda pg: pg.evaluate("""() => { const ids = Array.from(document.querySelectorAll('#track > .page')).filter(e => getComputedStyle(e).display !== 'none').map(e => e.id);
        return ids[Array.from(document.getElementById('dots').children).findIndex(e => e.className === 'on')]; }""")
    wipe = lambda pg: pg.evaluate("""() => { const w = document.getElementById('wipe'); if (!w) return 'missing'; return getComputedStyle(w).display === 'none' ? 'off' : (getComputedStyle(w).backgroundColor === 'rgb(255, 255, 255)' ? 'white' : 'black'); }""")

    # ---- 1. the Stream Deck is not a resting place for more than 10 minutes
    pg = load("page=deck&time=10:00:00&playing=0&play=off")
    check(on_page(pg) == "pd", "starts on the Stream Deck page (%s)" % on_page(pg))
    adv(pg, 9 * MIN)
    check(on_page(pg) == "pd", "9 minutes untouched: still on the deck")
    touch(pg); adv(pg, 9 * MIN)
    check(on_page(pg) == "pd", "a touch restarts the 10 minutes")
    adv(pg, 2 * MIN)
    check(on_page(pg) == "p0", "10+ minutes untouched: back on the clock page (%s)" % on_page(pg))
    adv(pg, 20 * MIN)
    check(on_page(pg) == "p0", "and it stays on the clock page")
    pg.close()

    # ---- 3. the night wipe
    q = "page=clock&playing=0&play=off&"
    pg = load(q + "time=10:00:00"); adv(pg, 5 * MIN)
    check(wipe(pg) == "off", "10:00: no wipe")
    pg.close()
    pg = load(q + "time=05:00:00"); adv(pg, 5 * MIN)
    check(wipe(pg) == "off", "05:00: no wipe (the window is 04:00 to 04:59)")
    pg.close()
    pg = load(q + "time=04:00:30")
    check(wipe(pg) == "off", "04:00 but the clock was touched a moment ago (page just opened): not yet")
    adv(pg, 130000)
    check(wipe(pg) == "white", "04:00, 2+ minutes untouched: the wipe starts with white (%s)" % wipe(pg))
    pg.screenshot(path=os.path.join(UI, "preview", "wipe-white.png"))
    adv(pg, 4000); check(wipe(pg) == "black", "4 s later: black")
    adv(pg, 4000); check(wipe(pg) == "white", "4 s later: white again")
    adv(pg, 180000)
    check(wipe(pg) == "off", "after 3 minutes it ends")
    adv(pg, 10 * MIN)
    check(wipe(pg) == "off", "and does not start again the same night (still within the 04:00 hour)")
    pg.close()
    pg = load(q + "time=04:00:30"); adv(pg, 130000)
    check(wipe(pg) == "white", "again: running")
    touch(pg); pg.wait_for_timeout(300)
    check(wipe(pg) == "off", "a touch ends the wipe at once")
    adv(pg, 10 * MIN)
    check(wipe(pg) == "off", "and it does not come back that night")
    pg.close()
    pg = load("page=clock&playing=1&time=04:00:30"); adv(pg, 200000)
    check(wipe(pg) == "off", "music playing: no wipe")
    pg.close()
    check(errs == [], "no page errors %s" % errs[:2])
    b.close()
print("\nALL OK" if not fails else "\nFAILED: %d" % len(fails))
sys.exit(1 if fails else 0)
