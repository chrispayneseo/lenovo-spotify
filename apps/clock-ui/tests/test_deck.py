#!/usr/bin/env python3
"""Headless-browser check of the Stream Deck page (page 5): it only exists while a Mac is docked (laptop connected), it targets the docked Mac,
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
window.__t = 1790000000000; Date.now = () => window.__t; window.__noBurn = true;
window.__sent = []; window.__cfg = %s;
window.Android = {isNative: true, tz: () => '', setNight(){}, beat(){}, weather: () => '',
  deckConfigured: () => window.__cfg.length > 0, deckMacs: () => JSON.stringify(window.__cfg), deckSnapshot: () => JSON.stringify(window.__snap || []),
  lastPage: () => window.__last || '', setLastPage(p){ (window.__lastSet = window.__lastSet || []).push(p); },
  deckSend(m, a, arg){ window.__sent.push([m, a, arg]); return 'id' + window.__sent.length; }};
"""
ALL = ['open_spotify', 'open_pocketcasts', 'open_website', 'open_claude_new', 'open_chatgpt_new', 'open_terminal', 'mic_toggle', 'open_alfred']
NOW = 1790000000
fails = []

def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        fails.append(msg)

def state(mac, docked=True, since=NOW - 7200, actions=ALL, muted=False, online=True, ts=NOW, ssh=(), pods=()):
    return {'type': 'state', 'mac': mac, 'docked': docked, 'dockedSince': since if docked else None, 'actions': list(actions) + (['ssh_connect'] if ssh else []) + (['open_podcast'] if pods else []),
            'ssh': list(ssh), 'podcasts': [{'n': n, 't': t} for n, t in pods], 'micMuted': muted, 'online': online, 'ts': ts}

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []

    def load(cfg, query="theme=day&page=deck", snap=None):
        # the deck page only exists while a Mac is docked, so by default every configured Mac starts docked (as if its last report had been remembered);
        # pass snap=[] to start with nothing heard
        if snap is None: snap = [state(m) for m in cfg]
        pg = b.new_page(viewport={"width": 800, "height": 480})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script((INIT % json.dumps(cfg)) + "window.__snap = %s;" % json.dumps(snap))
        pg.goto("file://" + UI + "/index.html?" + query)
        pg.wait_for_timeout(400)
        return pg

    # ---- not set up: no page ----
    pg = load([], "theme=day")
    check(pg.evaluate("document.getElementById('dots').children.length") == 5 and pg.evaluate("getComputedStyle(document.getElementById('pd')).display") == 'none',
          "no Mac set up: no deck page, still 5 dots (clock, agenda, weather, podcasts, football)")
    pg.close()

    # ---- set up, nothing heard yet: no page (it only exists while a Mac is docked) ----
    pg = load(['personal', 'work'], "theme=day", snap=[])
    dots = lambda: pg.evaluate("document.getElementById('dots').children.length")
    txt = lambda i: pg.evaluate("document.getElementById('%s').textContent" % i)
    btns = lambda: pg.evaluate("Array.from(document.querySelectorAll('.dkb')).map(b => [b.getAttribute('data-a'), b.className, b.textContent])")
    on = lambda: [a for a, c, t in btns() if 'off' not in c.split()]
    push = lambda o: (pg.evaluate("o => window.__deck(o)", o), pg.wait_for_timeout(80))
    advance = lambda s: (pg.evaluate("s => { window.__t += s * 1000; }", s), pg.wait_for_timeout(1300))
    check(dots() == 5 and pg.evaluate("getComputedStyle(document.getElementById('pd')).display") == 'none', "Macs set up but none heard from: no deck page, 5 dots")
    check(txt('dkname') == 'No Mac docked' and 'Personal: no news yet' in txt('dksub') and 'Work: no news yet' in txt('dksub'), "nothing heard: 'No Mac docked' and what is missing")
    check(len(btns()) == 8 and on() == [], "8 buttons, all greyed out (in the page that is not shown)")
    push(state('personal', docked=False)); push(state('work', online=False, ts=NOW + 1))
    check(dots() == 5, "Macs reporting 'not docked' or offline: still no deck page")
    push(state('work', ts=NOW + 2))
    check(dots() == 6 and pg.evaluate("getComputedStyle(document.getElementById('pd')).display") != 'none', "a Mac docks: the deck page appears (6 dots)")
    push(state('work', docked=False, ts=NOW + 3))
    check(dots() == 5, "it undocks: the page goes again")
    push(state('work', ts=NOW + 4)); advance(40 * 60)
    check(dots() == 5, "docked but silent for 40 minutes (counts as offline): the page goes")
    push(state('work', ts=NOW + 40 * 60))
    check(dots() == 6, "it reports again: the page returns")
    pg.close()
    # ---- the deck page on screen: the flow starts with the personal Mac docked ----
    pg = load(['personal', 'work'], "theme=day&page=deck", snap=[state('personal', ssh=['alfred']), state('work', docked=False)])
    dots = lambda: pg.evaluate("document.getElementById('dots').children.length")
    txt = lambda i: pg.evaluate("document.getElementById('%s').textContent" % i)
    btns = lambda: pg.evaluate("Array.from(document.querySelectorAll('.dkb')).map(b => [b.getAttribute('data-a'), b.className, b.textContent])")
    on = lambda: [a for a, c, t in btns() if 'off' not in c.split()]
    push = lambda o: (pg.evaluate("o => window.__deck(o)", o), pg.wait_for_timeout(80))
    advance = lambda s: (pg.evaluate("s => { window.__t += s * 1000; }", s), pg.wait_for_timeout(1300))
    check(dots() == 6, "a Mac docked: the deck adds a dot (6)")
    check(pg.evaluate("Math.round(document.getElementById('pd').getBoundingClientRect().left)") == 0, "?page=deck opens on the deck")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-none-day.png"))

    # ---- one Mac docked ----
    push(state('personal', ssh=['alfred']))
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

    # ---- a Mac can name the app button (the work Mac's Alfred button opens Slack) ----
    pg.evaluate("o => window.__deck(o)", dict(state('work'), actions=ALL, appLabel='Slack', ts=NOW + 5)); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelector('[data-a=open_alfred]').textContent") == 'Slack' and 'off' not in pg.evaluate("document.querySelector('[data-a=open_alfred]').className").split(), "the app button shows the Mac's own label (Slack) and is live")
    pg.evaluate("o => window.__deck(o)", dict(state('work'), actions=ALL, appLabel='<img src=x>', ts=NOW + 6)); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelector('[data-a=open_alfred]').textContent") == 'Alfred', "an unsafe label is ignored")
    # ---- Gemini takes the Terminal slot on a Mac that has it; its long press lists the launchers ----
    gem = dict(state('work'), actions=[x for x in ALL if x != 'open_terminal'] + ['open_gemini', 'open_launcher'], launchers=[{'n': 'ai_studio', 't': 'AI Studio'}, {'n': 'notebook', 't': 'Gemini Notebook'}], ts=NOW + 10)
    pg.evaluate("o => window.__deck(o)", gem); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelector('[data-a=open_gemini]') !== null && document.querySelector('[data-a=open_terminal]') === null") and 'hold: more' in pg.evaluate("document.querySelector('[data-a=open_gemini]').textContent"), "a Mac with Gemini and no Terminal shows Gemini in that slot, with 'hold: more'")
    n = len(pg.evaluate("window.__sent")); pg.click("[data-a=open_gemini]"); pg.wait_for_timeout(200)
    check(pg.evaluate("window.__sent")[n:] == [['work', 'open_gemini', '']], "tapping Gemini sends open_gemini")
    box = pg.evaluate("(function(){var r=document.querySelector('[data-a=open_gemini]').getBoundingClientRect();return [r.left + r.width / 2, r.top + r.height / 2]})()")
    pg.mouse.move(box[0], box[1]); pg.mouse.down(); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(200)
    check(pg.evaluate("document.getElementById('dksheet').className") == 'open' and 'AI Studio' in pg.evaluate("document.getElementById('dkslist').innerText") and 'Gemini Notebook' in pg.evaluate("document.getElementById('dkslist').innerText"), "long-press Gemini: a list with AI Studio and Gemini Notebook")
    n = len(pg.evaluate("window.__sent")); pg.click("#dkslist [data-n=ai_studio]"); pg.wait_for_timeout(200)
    check(pg.evaluate("window.__sent")[n:] == [['work', 'open_launcher', 'ai_studio']], "choosing one sends open_launcher with its name only")
    pg.evaluate("o => window.__deck(o)", dict(gem, launchers=[{'n': 'ai_studio', 't': 'AI Studio'}], ts=NOW + 11)); pg.wait_for_timeout(200)
    n = len(pg.evaluate("window.__sent"))
    pg.mouse.move(box[0], box[1]); pg.mouse.down(); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(200)
    check(pg.evaluate("window.__sent")[n:] == [['work', 'open_launcher', 'ai_studio']], "with a single launcher, the long press opens it straight away")
    pg.evaluate("o => window.__deck(o)", dict(state('work'), actions=ALL, appLabel='Slack', ts=NOW + 12)); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelector('[data-a=open_terminal]') !== null"), "a Mac with Terminal keeps Terminal in that slot")

    # ---- no answer ----
    pg.click("[data-a=open_spotify]"); pg.wait_for_timeout(12400)
    check('No answer from Work' in txt('wtoast') and 'busy' not in pg.evaluate("document.querySelector('[data-a=open_spotify]').className"), "no ack in 12 s: a message and the busy look clears")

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

    # ---- order: the deck is second, right after the clock ----
    pg = load(['personal'], "theme=day&page=clock")
    pg.evaluate("o => window.__deck(o)", state('personal')); pg.wait_for_timeout(100)
    left = lambda i: pg.evaluate("Math.round(document.getElementById('%s').getBoundingClientRect().left)" % i)
    swipe = lambda x0, x1: (pg.mouse.move(x0, 200), pg.mouse.down(), pg.mouse.move(x1, 205, steps=8), pg.mouse.up(), pg.evaluate('window.__t += 1000'), pg.wait_for_timeout(600))
    check(left('p0') == 0, "starts on the clock")
    swipe(600, 250)
    check(left('pd') == 0, "one swipe left from the clock lands on the deck")
    n = len(pg.evaluate("window.__sent"))
    swipe(300, 650)
    check(left('p0') == 0 and len(pg.evaluate("window.__sent")) == n, "a swipe that starts on a button goes back to the clock and presses nothing")
    swipe(600, 250); swipe(600, 250)
    check(left('p7') == 0, "the next page after the deck is the agenda")
    swipe(600, 250)
    check(left('p3') == 0, "then weather (clock, deck, agenda, weather, podcasts, football)")
    swipe(600, 250)
    check(left('p8') == 0, "then podcasts")
    swipe(600, 250)
    check(left('p6') == 0, "then football, the last page")
    swipe(600, 250)
    check(left('p6') == 0 and pg.evaluate("document.getElementById('dots').children.length") == 6, "nothing after football: 6 dots")
    pg.close()

    # ---- the deck is not a resting place for more than 10 minutes (screen care, v59); other pages drift back to the clock sooner ----
    pg = load(['personal'], "theme=day&page=deck")
    pg.evaluate("o => window.__deck(o)", state('personal')); pg.wait_for_timeout(100)
    pg.evaluate("window.__t += 9 * 60 * 1000"); pg.wait_for_timeout(6500)
    check(left('pd') == 0, "left alone for 9 minutes: still on the deck")
    pg.evaluate("window.__t += 2 * 60 * 1000"); pg.wait_for_timeout(2500)
    check(left('p0') == 0 and left('pd') != 0, "left alone for 11 minutes: back on the clock page")
    pg.close()
    pg = load(['personal'], "theme=day&page=weather")
    pg.evaluate("window.__t += 10 * 60 * 1000"); pg.wait_for_timeout(6500)
    check(left('p0') == 0, "control: the weather page does drift back to the clock")
    pg.close()

    # ---- remembered across a restart ----
    pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script((INIT % json.dumps(['personal'])) + "window.__last = 'deck'; window.__snap = %s;" % json.dumps([state('personal')]))
    pg.goto("file://" + UI + "/index.html?theme=day"); pg.wait_for_timeout(500)
    check(left('pd') == 0, "after a restart with the deck remembered and its Mac still docked, it opens on the deck")
    swipe(300, 650)
    check(pg.evaluate("window.__lastSet").count('deck') >= 1 and pg.evaluate("window.__lastSet")[-1] == '', "leaving the deck clears the remembered page")
    swipe(600, 250)
    check(pg.evaluate("window.__lastSet")[-1] == 'deck', "arriving on the deck remembers it")
    pg.close()
    pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script((INIT % json.dumps(['personal'])) + "window.__last = 'deck'; window.__snap = %s;" % json.dumps([state('personal', docked=False)]))
    pg.goto("file://" + UI + "/index.html?theme=day"); pg.wait_for_timeout(500)
    check(left('p0') == 0 and pg.evaluate("document.getElementById('dots').children.length") == 5, "deck remembered but its Mac is not docked now: opens on the clock, no deck page")
    pg.close()
    pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script((INIT % json.dumps([])) + "window.__last = 'deck';")
    pg.goto("file://" + UI + "/index.html?theme=day"); pg.wait_for_timeout(500)
    check(left('p0') == 0, "deck remembered but no Mac set up any more: opens on the clock")
    pg.close()

    # ---- header: time and weather above the tiles ----
    pg = load(['personal'], "theme=day&page=deck&time=10:42")
    pg.evaluate("o => window.__deck(o)", state('personal', ssh=['alfred'])); pg.wait_for_timeout(100)
    check(txt('dktime') == '10:42', "the header shows the time")
    check(txt('dkwx') == '', "no weather yet: nothing is shown instead of a guess")
    pg.evaluate("w => window.__weather(w)", {'at': NOW * 1000, 'place': 'Home', 't': 14, 'feels': 12, 'code': 2, 'day': True, 'wind': 5, 'dir': 'N',
        'days': [{'date': '2026-10-01', 'code': 2, 'hi': 17, 'lo': 9, 'pop': 20}], 'hours': [], 'rain': {'state': 'none'}, 'sun': {'rise': '06:58', 'set': '18:10'}})
    pg.wait_for_timeout(150)
    check(txt('dkwx') == '14° · Partly cloudy' and pg.evaluate("document.querySelectorAll('#dkwx svg').length") == 1, "weather appears with icon, temperature and the conditions")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-header-day.png"))
    pg.evaluate("window.__tick('10:43:05')"); pg.wait_for_timeout(1300)
    check(txt('dktime') == '10:43', "the time moves on with the clock")
    pg.evaluate("window.__t += 4 * 3600 * 1000"); pg.wait_for_timeout(1300)
    check(txt('dkwx') == '', "weather older than 3 hours is dropped, like on the clock page")
    pg.close()
    pg = load(['personal', 'work'], "theme=day&page=deck&time=09:05")
    pg.evaluate("o => window.__deck(o)", state('personal', ssh=['alfred'])); pg.evaluate("o => window.__deck(o)", state('work', since=NOW - 600, ts=NOW + 1)); pg.wait_for_timeout(150)
    check(pg.evaluate("(a => { var p = document.getElementById('dkpick').getBoundingClientRect(), r = document.getElementById('dkright').getBoundingClientRect(), rg = document.createRange(); rg.selectNodeContents(document.getElementById('dkname')); var n = rg.getBoundingClientRect(); return p.left > n.right + 10 && p.right < r.left - 10; })()"), "with two docked Macs the picker fits between the name and the time")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-header-two-day.png"))
    pg.close()

    # ---- Terminal: short press opens it, long press ssh's to the Mac's host ----
    pg = load(['personal'])
    btn = lambda a: pg.evaluate("(a => { var r = document.querySelector('[data-a=' + a + ']').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })('%s')" % a)
    sent = lambda: pg.evaluate("window.__sent")
    caption = lambda a: pg.evaluate("document.querySelector('[data-a=%s] small').textContent" % a)
    pg.evaluate("o => window.__deck(o)", state('personal', ssh=['alfred'])); pg.wait_for_timeout(100)
    check(caption('open_terminal') == 'hold: alfred' and caption('open_spotify') == '', "Terminal says what holding it does; the other buttons have no caption")
    x, y = btn('open_terminal')
    pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.up(); pg.wait_for_timeout(150)
    check(sent() == [['personal', 'open_terminal', '']], "short press: just opens Terminal")
    pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(900)
    check(sent()[1:] == [['personal', 'ssh_connect', 'alfred']], "long press: Terminal ssh's to alfred (sent while still holding)")
    pg.mouse.up(); pg.wait_for_timeout(200)
    check(len(sent()) == 2, "letting go after a long press does not also open plain Terminal")
    check('busy' in pg.evaluate("document.querySelector('[data-a=open_terminal]').className"), "the Terminal button shows it is waiting")
    for i in ('id1', 'id2'): pg.evaluate("o => window.__deck(o)", {'type': 'ack', 'mac': 'personal', 'id': i, 'ok': True, 'err': None, 'ts': NOW})
    pg.wait_for_timeout(100)
    check('busy' not in pg.evaluate("document.querySelector('[data-a=open_terminal]').className"), "the ack clears it")
    sx, sy = btn('open_terminal')
    pg.mouse.move(sx, sy); pg.mouse.down(); pg.mouse.move(sx - 100, sy + 4, steps=6); pg.wait_for_timeout(900); pg.evaluate('window.__t += 900'); pg.mouse.up(); pg.wait_for_timeout(200)
    check(len(sent()) == 2, "a swipe that starts on Terminal is neither a press nor a long press")
    pg.evaluate('window.__t += 1000'); pg.wait_for_timeout(600)      # the fake clock stands still: move it on, and let the page settle back after the swipe
    x, y = btn('open_spotify'); pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(150)
    check(sent()[-1] == ['personal', 'open_spotify', ''], "holding any other button still just presses it")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-ssh-caption-day.png"))
    # several hosts: ask which
    pg.evaluate("o => window.__deck(o)", state('personal', ssh=['alfred', 'pi'], ts=NOW + 5)); pg.wait_for_timeout(100)
    check(caption('open_terminal') == 'hold: SSH', "several hosts: the caption just says SSH")
    x, y = btn('open_terminal'); pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(200)
    check(pg.evaluate("document.getElementById('dksheet').className") == 'open' and pg.evaluate("document.querySelectorAll('#dkslist .dev').length") == 2, "long press with two hosts opens a picker")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-ssh-picker-day.png"))
    n = len(sent()); pg.click("#dkslist [data-n=pi]"); pg.wait_for_timeout(150)
    check(sent()[n:] == [['personal', 'ssh_connect', 'pi']] and pg.evaluate("document.getElementById('dksheet').className") == '', "choosing a host sends it and closes the picker")
    # no ssh set up on this Mac
    pg.evaluate("o => window.__deck(o)", state('personal', ssh=[], ts=NOW + 9)); pg.wait_for_timeout(100)
    check(caption('open_terminal') == '', "no hosts: no caption")
    n = len(sent()); x, y = btn('open_terminal'); pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(150)
    check(len(sent()) == n and 'No SSH hosts' in pg.evaluate("document.getElementById('wtoast').textContent"), "no hosts: long press says so and sends nothing")
    pg.close()

    # ---- Pocket Casts has no long press any more; Terminal keeps its host list (also when there are many) ----
    pg = load(['personal'])
    btn = lambda a: pg.evaluate("(a => { var r = document.querySelector('[data-a=' + a + ']').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })('%s')" % a)
    sent = lambda: pg.evaluate("window.__sent")
    caption = lambda a: pg.evaluate("document.querySelector('[data-a=%s] small').textContent" % a)
    pg.evaluate("o => window.__deck(o)", dict(state('personal', ssh=['alfred', 'pi']), podcasts=[{'n': 'newsagents', 't': 'The News Agents'}], actions=ALL + ['ssh_connect', 'open_podcast'])); pg.wait_for_timeout(100)
    check(caption('open_pocketcasts') == '', "Pocket Casts has no 'hold' hint, even if the Mac still reports podcasts")
    x, y = btn('open_pocketcasts'); pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.up(); pg.wait_for_timeout(150)
    check(sent() == [['personal', 'open_pocketcasts', '']], "a tap opens Pocket Casts")
    pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(200)
    check(len(sent()) == 2 and sent()[-1] == ['personal', 'open_pocketcasts', ''] and pg.evaluate("document.getElementById('dksheet').className") == '', "holding it is just a slow tap: it opens Pocket Casts and no list appears")
    tx, ty = btn('open_terminal'); pg.mouse.move(tx, ty); pg.mouse.down(); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelector('#dksheetbox h3').textContent") == 'Open Terminal on' and pg.evaluate("document.querySelectorAll('#dkslist .dev').length") == 2, "the Terminal long press still lists its hosts")
    pg.click("#dkslist [data-n=pi]"); pg.wait_for_timeout(150)
    check(sent()[-1] == ['personal', 'ssh_connect', 'pi'] and pg.evaluate("document.getElementById('dksheet').className") == '', "choosing a host sends it and closes the list")
    pg.mouse.move(tx, ty); pg.mouse.down(); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(200)
    pg.mouse.click(400, 40); pg.wait_for_timeout(150)
    check(pg.evaluate("document.getElementById('dksheet').className") == '' and len(sent()) == 3, "tapping outside the list closes it without sending")
    many = ['host%d' % i for i in range(14)]
    pg.evaluate("o => window.__deck(o)", state('personal', ssh=many, ts=NOW + 6)); pg.wait_for_timeout(100)
    pg.mouse.move(tx, ty); pg.mouse.down(); pg.wait_for_timeout(900); pg.mouse.up(); pg.wait_for_timeout(200)
    check(pg.evaluate("(l => l.scrollHeight > l.clientHeight && l.clientHeight <= 290 && document.getElementById('dksheetbox').getBoundingClientRect().height <= 420)(document.getElementById('dkslist'))"), "14 hosts: the list scrolls inside a box that fits the screen")
    pg.close()

    # ---- music starts while you are on the deck: jump to Now Playing; when it ends come back to the deck, not the clock ----
    def music(pg, **kw):
        d = dict(id='a', title='Golden Hour', artist='Sunday Drive', album='Long Light', duration=200, progress=50, playing=True, device='kitchen', supportsVolume=True, volume=30)
        d.update(kw); pg.evaluate("o => window.__state(o)", d); pg.wait_for_timeout(120)
    def settle(pg, secs):
        pg.evaluate("s => { window.__t += s * 1000; }", secs); pg.wait_for_timeout(1500)
    for label, query, home in (("deck", "theme=day&page=deck", 'pd'), ("clock", "theme=day&page=clock", 'p0')):
        pg = load(['personal'], query)
        pg.evaluate("o => window.__deck(o)", state('personal')); pg.wait_for_timeout(100)
        lf = lambda i: pg.evaluate("Math.round(document.getElementById('%s').getBoundingClientRect().left)" % i)
        check(lf(home) == 0, "%s: start on it" % label)
        music(pg, playing=False)
        check(lf(home) == 0, "%s: nothing playing, nothing moves" % label)
        music(pg)
        pg.wait_for_timeout(500)
        check(lf('p1') == 0, "%s: music starts and the clock jumps to Now Playing" % label)
        music(pg, playing=False); settle(pg, 90)
        check(lf(home) == 0 and pg.evaluate("document.getElementById('dots').children.length") == 6, "%s: the music stopped for over a minute: back to the %s, not to the other one" % (label, label))
        pg.close()
    # already playing when you swipe to the deck: no jump
    pg = load(['personal'], "theme=day&page=clock"); music(pg)
    pg.evaluate("o => window.__deck(o)", state('personal')); pg.wait_for_timeout(100)
    swp = lambda x0, x1: (pg.mouse.move(x0, 200), pg.mouse.down(), pg.mouse.move(x1, 205, steps=8), pg.mouse.up(), pg.evaluate('window.__t += 1000'), pg.wait_for_timeout(600))
    swp(250, 600); swp(250, 600)   # it jumped to Now Playing when the music started; two pages back is the deck (the agenda is between)
    check(pg.evaluate("Math.round(document.getElementById('pd').getBoundingClientRect().left)") == 0, "music already playing: swiping to the deck stays on the deck")
    settle(pg, 5)
    check(pg.evaluate("Math.round(document.getElementById('pd').getBoundingClientRect().left)") == 0, "and the playing music does not pull it away again")
    pg.close()
    # Pocket Casts playing in another app (kind remote) also jumps
    pg = load(['personal'], "theme=day&page=deck"); pg.evaluate("o => window.__deck(o)", state('personal')); pg.wait_for_timeout(100)
    music(pg, kind='remote', id='pr:e1', title='An episode', artist='The News Agents', device='Pocket Casts', supportsVolume=False); pg.wait_for_timeout(400)
    check(pg.evaluate("Math.round(document.getElementById('p1').getBoundingClientRect().left)") == 0, "a podcast playing in another Pocket Casts app also jumps from the deck")
    pg.close()

    # ---- logos: real brand logos, in colour by day and in the text colour at night ----
    pg = load(['personal'])
    pg.evaluate("o => window.__deck(o)", state('personal')); pg.wait_for_timeout(150)
    col = lambda a: pg.evaluate("getComputedStyle(document.querySelector('[data-a=%s] svg')).color" % a)
    check(pg.evaluate("document.querySelectorAll('.dkb svg.logo').length") == 5, "Spotify, Pocket Casts, Chrome, Claude and ChatGPT carry logos")
    check(pg.evaluate("document.querySelector('[data-a=open_website]').textContent") == 'Chrome', "the website button is now the Chrome button")
    check(col('open_spotify') == 'rgb(30, 215, 96)' and col('open_claude_new') == 'rgb(217, 119, 87)' and col('open_pocketcasts') == 'rgb(244, 62, 55)', "by day the logos are in their brand colours")
    check(pg.evaluate("Array.from(document.querySelectorAll('.dkb svg.logo path')).every(p => p.getAttribute('d').length > 300)"), "the logos are built into the page (inline paths, nothing fetched)")
    pg.close()
    pg = load(['personal'], "theme=night&page=deck")
    pg.evaluate("o => window.__deck(o)", state('personal')); pg.wait_for_timeout(150)
    check(col('open_spotify') == 'rgb(255, 255, 255)', "at night they follow the text colour instead")
    pg.close()
    pg = load(['personal'], "theme=night&tint=amber&page=deck")
    pg.evaluate("o => window.__deck(o)", state('personal', ssh=['alfred'])); pg.wait_for_timeout(150)
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "deck-night-amber.png"))
    pg.close()

    # ---- night look ----
    pg = load(['personal'], "theme=night&page=deck")
    pg.evaluate("o => window.__deck(o)", state('personal', muted=True, ssh=['alfred'])); pg.wait_for_timeout(150)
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
