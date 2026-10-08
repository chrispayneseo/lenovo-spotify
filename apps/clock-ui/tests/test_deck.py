#!/usr/bin/env python3
"""Headless-browser check of the Stream Deck page (page 5): it only exists once a Mac is set up, it targets the docked Mac,
greys out what that Mac does not support, sends named actions through the bridge, handles acks, timeouts, stale Macs and
two docked Macs. Fake clock and fake `Android` bridge: no device, no network.
    pip install playwright && python3 apps/clock-ui/tests/test_deck.py
"""
import glob, json, os, sys
from playwright.sync_api import sync_playwright

UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREVIEW = os.path.join(UI, "preview")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
SHOTS = "--shots" in sys.argv
INIT = """
window.__t = 1790000000000; Date.now = () => window.__t;
window.__sent = []; window.__cfg = %s;
window.Android = {isNative: true, tz: () => '', setNight(){}, focusSave(){}, focusLoad: () => '', beat(){}, weather: () => '',
  deckConfigured: () => window.__cfg.length > 0, deckMacs: () => JSON.stringify(window.__cfg), deckSnapshot: () => '[]',
  deckSend(m, a, arg){ window.__sent.push([m, a, arg]); return 'id' + window.__sent.length; }};
"""
ALL = ['open_spotify', 'open_pocketcasts', 'open_website', 'open_claude_new', 'open_chatgpt_new', 'open_terminal', 'mic_toggle', 'open_alfred']
NOW = 1790000000
fails = []

def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        fails.append(msg)

def state(mac, docked=True, since=NOW - 7200, actions=ALL, muted=False, online=True, ts=NOW):
    return {'type': 'state', 'mac': mac, 'docked': docked, 'dockedSince': since if docked else None, 'actions': actions, 'micMuted': muted, 'online': online, 'ts': ts}

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []

    def load(cfg, query="theme=day&page=deck"):
        pg = b.new_page(viewport={"width": 800, "height": 480})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script(INIT % json.dumps(cfg))
        pg.goto("file://" + UI + "/index.html?" + query)
        pg.wait_for_timeout(400)
        return pg

    # ---- not set up: no page ----
    pg = load([], "theme=day")
    check(pg.evaluate("document.getElementById('dots').children.length") == 3 and pg.evaluate("getComputedStyle(document.getElementById('pd')).display") == 'none',
          "no Mac set up: no deck page, still 3 dots")
    pg.close()

    # ---- set up, nothing heard yet ----
    pg = load(['personal', 'work'])
    dots = lambda: pg.evaluate("document.getElementById('dots').children.length")
    txt = lambda i: pg.evaluate("document.getElementById('%s').textContent" % i)
    btns = lambda: pg.evaluate("Array.from(document.querySelectorAll('.dkb')).map(b => [b.getAttribute('data-a'), b.className, b.textContent])")
    on = lambda: [a for a, c, t in btns() if 'off' not in c.split()]
    push = lambda o: (pg.evaluate("o => window.__deck(o)", o), pg.wait_for_timeout(80))
    advance = lambda s: (pg.evaluate("s => { window.__t += s * 1000; }", s), pg.wait_for_timeout(1300))
    check(dots() == 4, "set up: the deck adds a 4th dot")
    check(pg.evaluate("Math.round(document.getElementById('pd').getBoundingClientRect().left)") == 0, "?page=deck opens on the deck")
    check(txt('dkname') == 'No Mac docked' and 'Personal: no news yet' in txt('dksub') and 'Work: no news yet' in txt('dksub'), "nothing heard: 'No Mac docked' and what is missing")
    check(len(btns()) == 8 and on() == [], "8 buttons, all greyed out")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-none-day.png"))

    # ---- one Mac docked ----
    push(state('personal'))
    push(state('work', docked=False))
    check(txt('dkname') == 'Personal Mac' and txt('dksub').startswith('Docked 2 h ago'), "docked Mac is the target, with how long it has been docked")
    check(len(on()) == 8, "every action it supports is enabled")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-personal-day.png"))
    pg.click("[data-a=open_spotify]")
    check(pg.evaluate("window.__sent") == [['personal', 'open_spotify', '']], "tap sends the named action to the docked Mac, nothing else")
    check('busy' in pg.evaluate("document.querySelector('[data-a=open_spotify]').className"), "the button shows it is waiting for the Mac")
    push({'type': 'ack', 'mac': 'personal', 'id': 'id1', 'ok': True, 'err': None, 'ts': NOW})
    check('busy' not in pg.evaluate("document.querySelector('[data-a=open_spotify]').className"), "an ok ack clears the busy look")
    pg.click("[data-a=open_website]")
    check(pg.evaluate("window.__sent")[-1] == ['personal', 'open_website', 'site1'], "the website button sends the site name, not a URL")
    push({'type': 'ack', 'mac': 'personal', 'id': 'id2', 'ok': False, 'err': 'not available', 'ts': NOW})
    check('Personal: not available' in txt('wtoast'), "a failed ack is shown to the user")

    # ---- mic state ----
    push(state('personal', muted=True, ts=NOW + 1))
    mic = [x for x in btns() if x[0] == 'mic_toggle'][0]
    check('on' in mic[1].split() and mic[2] == 'Mic muted', "mic muted: the button is lit and says so")
    push(state('personal', muted=False, ts=NOW))
    check([x for x in btns() if x[0] == 'mic_toggle'][0][2] == 'Mic muted', "an older state (earlier timestamp) is ignored")
    if SHOTS:
        pg.screenshot(path=os.path.join(PREVIEW, "deck-mic-muted-day.png"))

    # ---- per-Mac actions, two docked, the picker ----
    push(state('work', since=NOW - 600, actions=ALL[:7], ts=NOW + 2))
    check(txt('dkname') == 'Work Mac', "two docked: the one docked most recently wins")
    check('open_alfred' not in on() and len(on()) == 7, "the work Mac does not support Alfred: that button is greyed out")
    check(pg.evaluate("document.querySelectorAll('#dkpick button').length") == 2, "two docked: a picker with both names")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-two-docked-day.png"))
    pg.click("#dkpick [data-pick=personal]")
    check(txt('dkname') == 'Personal Mac' and len(on()) == 8, "picking a Mac switches the target and its buttons")
    pg.click("[data-a=open_terminal]")
    check(pg.evaluate("window.__sent")[-1] == ['personal', 'open_terminal', ''], "the next tap goes to the picked Mac")

    # ---- a grey button does nothing ----
    pg.click("#dkpick [data-pick=work]")
    n = len(pg.evaluate("window.__sent")); pg.click("[data-a=open_alfred]", force=True)
    check(len(pg.evaluate("window.__sent")) == n, "tapping a greyed-out button sends nothing")

    # ---- no answer ----
    pg.click("[data-a=open_spotify]"); pg.wait_for_timeout(6400)
    check('No answer from Work' in txt('wtoast') and 'busy' not in pg.evaluate("document.querySelector('[data-a=open_spotify]').className"), "no ack in 6 s: a message and the busy look clears")

    # ---- stale ----
    advance(40 * 60)
    check(txt('dkname') == 'No Mac docked' and 'offline' in txt('dksub') and on() == [], "no word for 40 minutes: both Macs count as offline, buttons grey")
    push(state('personal', ts=NOW + 40 * 60))
    check(txt('dkname') == 'Personal Mac', "a fresh state brings it back")
    push(state('personal', docked=False, ts=NOW + 40 * 60 + 5))
    check(txt('dkname') == 'No Mac docked' and 'Personal: not docked' in txt('dksub'), "unplugged: not docked")
    push(state('personal', online=False, ts=NOW + 40 * 60 + 9))
    check('Personal: offline' in txt('dksub'), "agent shut down: offline")
    pg.close()

    # ---- swiping to the deck from the weather page; dots; the deck is last ----
    pg = load(['personal'], "theme=day&page=weather")
    pg.evaluate("o => window.__deck(o)", state('personal')); pg.wait_for_timeout(100)
    pg.mouse.move(600, 200); pg.mouse.down(); pg.mouse.move(250, 205, steps=8); pg.mouse.up(); pg.wait_for_timeout(600)
    check(pg.evaluate("Math.round(document.getElementById('pd').getBoundingClientRect().left)") == 0, "swiping left from the weather page lands on the deck")
    n = len(pg.evaluate("window.__sent"))
    pg.mouse.move(400, 200); pg.mouse.down(); pg.mouse.move(100, 205, steps=8); pg.mouse.up(); pg.wait_for_timeout(600)
    check(pg.evaluate("Math.round(document.getElementById('pd').getBoundingClientRect().left)") == 0 and len(pg.evaluate("window.__sent")) == n,
          "swiping further stays on the deck, and a swipe that starts or ends on a button does not press it")
    pg.mouse.move(250, 200); pg.mouse.down(); pg.mouse.move(650, 205, steps=8); pg.mouse.up(); pg.wait_for_timeout(600)
    check(pg.evaluate("Math.round(document.getElementById('p3').getBoundingClientRect().left)") == 0, "swiping right goes back to the weather page")
    pg.close()

    # ---- night look ----
    pg = load(['personal'], "theme=night&page=deck")
    pg.evaluate("o => window.__deck(o)", state('personal', muted=True)); pg.wait_for_timeout(150)
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-personal-night.png"))
    pg.close()

    # ---- desktop preview mode (no bridge) ----
    pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("file://" + UI + "/index.html?theme=day&page=deck&dock=both"); pg.wait_for_timeout(400)
    check(pg.evaluate("document.querySelectorAll('.dkb').length") == 8 and pg.evaluate("document.querySelectorAll('#dkpick button').length") == 2, "the desktop preview shows the deck with demo data")
    pg.close()
    check(not errs, "no page errors %s" % errs)

print("RESULT: " + ("all checks passed" if not fails else "%d FAILED" % len(fails)))
sys.exit(1 if fails else 0)
