#!/usr/bin/env python3
"""Headless-browser check of the control panel that pulls down from the top edge: the gesture, the brightness override (and its two
ways of ending: the next sunrise/sunset, or an hour without any touch), the volume slider, the tiles (wake word, day/night, night
colour, docked Mac's mic, log, updates) and the Wi-Fi line. Fake clock and fake `Android` bridge: no device, no network.
    pip install playwright && python3 apps/clock-ui/tests/test_panel.py [--shots]
"""
import glob, json, os, sys
from playwright.sync_api import sync_playwright

UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PREVIEW = os.path.join(UI, "preview")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
SHOTS = "--shots" in sys.argv
INIT = """
window.__t = 1790000000000; Date.now = () => window.__t;
window.__calls = []; window.__log = '';
window.Android = {isNative: () => true, tz: () => '', setNight(){}, focusSave(){}, focusLoad: () => '', beat(){}, weather: () => '',
  setBrightness(v){ __calls.push(['br', v]); },
  wifi: () => JSON.stringify(window.__wifi || {up: true, ssid: 'Home Wi-Fi', level: 3, rssi: -55}),
  wakeOn: () => !!window.__wakeOn, wakeToggle(){ window.__wakeOn = !window.__wakeOn; __calls.push(['wake', window.__wakeOn]); return window.__wakeOn; },
  volume(v){ __calls.push(['vol', v]); }, checkUpdate(){ __calls.push(['upd']); }, speakerLog: () => 'UPDATER idle (v43)\\nsecond line',
  setNightTint(t){ __calls.push(['tint', t]); },
  style: () => window.__style || 'classic', fx: () => window.__fx || '', setStyle(s, f){ __calls.push(['style', s, f]); },
  deckConfigured: () => !!window.__hasDeck, deckMacs: () => JSON.stringify(window.__hasDeck ? ['personal'] : []), deckSnapshot: () => '[]',
  deckSend(m, a, arg){ __calls.push(['deck', m, a, arg]); return 'id' + __calls.length; }};
"""
NOW = 1790000000
ALL = ['open_spotify', 'open_pocketcasts', 'open_website', 'open_claude_new', 'open_chatgpt_new', 'open_terminal', 'mic_toggle', 'open_alfred']
fails = []

def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        fails.append(msg)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []

    def load(query="time=12:00", deck=False, init=""):
        pg = b.new_page(viewport={"width": 800, "height": 480})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script(INIT + ("window.__hasDeck = true;" if deck else "") + init)
        pg.goto("file://" + UI + "/index.html?" + query)
        pg.wait_for_timeout(400)
        return pg

    def tools(pg):
        T = type("T", (), {})()
        T.top = lambda: pg.evaluate("Math.round(document.getElementById('cpbox').getBoundingClientRect().top)")
        T.opened = lambda: pg.evaluate("document.getElementById('cp').className") == 'show' and T.top() == 0
        T.closed = lambda: pg.evaluate("document.getElementById('cp').className") == ''
        T.text = lambda i: pg.evaluate("document.getElementById('%s').textContent" % i)
        T.calls = lambda: pg.evaluate("window.__calls")
        T.brs = lambda: [c[1] for c in T.calls() if c[0] == 'br']
        T.rect = lambda i: pg.evaluate("(function(){var r=document.getElementById('%s').getBoundingClientRect();return [r.left,r.top,r.width,r.height]})()" % i)
        def pull(y1=260, slow=False):
            pg.mouse.move(400, 10); pg.mouse.down(); pg.mouse.move(400, y1, steps=8)
            if slow: pg.evaluate("window.__t += 1000")
            pg.mouse.up(); pg.wait_for_timeout(450)
        T.pull = pull
        def advance(ms, wait=1400):
            pg.evaluate("ms => { window.__t += ms; }", ms); pg.wait_for_timeout(wait)
        T.advance = advance
        def drag_slider(i, frac):
            x, y, w, h = T.rect(i)
            pg.mouse.move(x + w * 0.5, y + h / 2); pg.mouse.down(); pg.mouse.move(x + w * frac, y + h / 2, steps=5); pg.mouse.up(); pg.wait_for_timeout(120)
        T.drag = drag_slider
        T.tile = lambda k: pg.evaluate("(function(){var e=document.querySelector('[data-t=%s]');return e?[e.className,e.textContent]:null})()" % k)
        def click_tile(k):
            pg.click("[data-t=%s]" % k); pg.wait_for_timeout(150)
        T.click = click_tile
        return T

    # ---- the gesture ----
    pg = load(); T = tools(pg)
    pg.evaluate("window.__state({idle: true})"); pg.wait_for_timeout(1300)          # nothing playing: clock, agenda, weather, podcasts, football
    check(T.closed(), "the panel starts closed")
    T.pull(260)
    check(T.opened(), "pulling down from the top edge opens the panel")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "panel-day.png"))
    check('on' in pg.evaluate("document.getElementById('cpauto').className").split() and T.text('cpbv') == '' and T.text('cpwifi') == 'Home Wi-Fi', "it shows Auto lit and the Wi-Fi name")
    check(pg.evaluate("document.querySelectorAll('#cpwifi rect[opacity=\"1\"]').length") == 3, "three of four signal bars are lit for level 3")
    pg.mouse.click(400, 440); pg.wait_for_timeout(450)
    check(T.closed(), "tapping outside the panel closes it")
    T.pull(260); pg.mouse.click(400, 352); pg.wait_for_timeout(450)
    check(T.closed(), "tapping the handle closes it")
    T.pull(260)
    pg.mouse.move(400, 330); pg.mouse.down(); pg.mouse.move(400, 200, steps=6); pg.mouse.up(); pg.wait_for_timeout(450)
    check(T.closed(), "swiping up on the panel's background closes it")
    T.pull(40, slow=True)
    check(T.closed(), "a short slow pull springs back shut")
    T.pull(70, slow=False)
    check(T.opened(), "a quick flick down opens it")
    pg.mouse.click(400, 440); pg.wait_for_timeout(450)
    pg.mouse.move(100, 10); pg.mouse.down(); pg.mouse.move(500, 14, steps=8); pg.mouse.up(); pg.wait_for_timeout(300)
    check(T.closed(), "a sideways swipe along the top edge does not open it")
    pg.mouse.move(600, 240); pg.mouse.down(); pg.mouse.move(150, 244, steps=8); pg.mouse.up(); pg.wait_for_timeout(600)
    check(abs(pg.evaluate("Math.round(document.getElementById('p7').getBoundingClientRect().left)")) <= 4 and T.closed(), "normal page swipes still work")        # up to 4 px: the burn-in guard may have the page nudged
    pg.evaluate("window.__t += 1000"); pg.close()

    # ---- brightness override ----
    pg = load("time=12:00&panel=1"); T = tools(pg); pg.wait_for_timeout(500)
    check(T.opened(), "?panel=1 opens it (for previews)")
    T.drag('cpbs', 0.5)
    b1 = T.brs()[-1]
    check(abs(b1 - 0.265) < 0.03 and T.text('cpbv') == str(int(b1 * 100 + 0.5)) + '%', "dragging the slider to the middle sets a window brightness (finer steps at the dim end) and shows the percentage")
    check('on' not in pg.evaluate("document.getElementById('cpauto').className").split() and 'sunset' in T.text('cpbn') and 'hour' in T.text('cpbn'), "the note says it ends at sunset or after an hour untouched")
    T.drag('cpbs', 0.0)
    check(T.brs()[-1] <= 0.03, "dragging to the far left goes very dim (2%)")
    T.drag('cpbs', 1.0)
    check(abs(T.brs()[-1] - 0.9) < 0.005 and T.text('cpbv') == '90%', "and to the far right is 90 percent, the cap (at full power the panel smears bright text): got %s, %s" % (T.brs()[-1], T.text('cpbv')))
    pg.click("#cpauto"); pg.wait_for_timeout(150)
    check(T.brs()[-1] == -1 and T.text('cpbv') == '' and 'on' in pg.evaluate("document.getElementById('cpauto').className").split(), "Auto hands control back")
    T.drag('cpbs', 0.6)
    T.advance(61 * 60 * 1000)
    check(T.brs()[-1] == -1, "an hour without touching: back to Auto")
    pg.close()
    pg = load("time=17:50"); T = tools(pg)
    pg.evaluate("w => { w.at = Date.now(); window.__weather(w); }", {'at': 0, 'place': '', 't': 14, 'feels': 12, 'code': 2, 'day': True, 'wind': 5, 'dir': 'N',
        'days': [{'date': '2026-10-01', 'code': 2, 'hi': 17, 'lo': 9, 'pop': 20}], 'hours': [], 'rain': {'state': 'none'}, 'sun': {'rise': '06:58', 'set': '18:10'}})
    T.pull(260); T.drag('cpbs', 0.7)
    n = len(T.brs())
    pg.evaluate("window.__tick('18:05:00')"); pg.wait_for_timeout(1300)
    check(T.brs()[-1] != -1 and len(T.brs()) == n, "before sunset the override holds")
    pg.evaluate("window.__tick('18:15:00')"); pg.wait_for_timeout(1300)
    check(T.brs()[-1] == -1, "after sunset the override ends by itself")
    pg.close()
    pg = load("time=05:30"); T = tools(pg)
    pg.evaluate("w => { w.at = Date.now(); window.__weather(w); }", {'at': 0, 'place': '', 't': 14, 'feels': 12, 'code': 2, 'day': True, 'wind': 5, 'dir': 'N',
        'days': [{'date': '2026-10-01', 'code': 2, 'hi': 17, 'lo': 9, 'pop': 20}], 'hours': [], 'rain': {'state': 'none'}, 'sun': {'rise': '06:58', 'set': '18:10'}})
    T.pull(260); T.drag('cpbs', 0.3)
    check('sunrise' in T.text('cpbn'), "set at night, the note says it ends at sunrise")
    pg.evaluate("window.__tick('07:05:00')"); pg.wait_for_timeout(1300)
    check(T.brs()[-1] == -1, "and it does end at sunrise")
    pg.close()

    # ---- volume ----
    pg = load("time=12:00"); T = tools(pg)
    pg.evaluate("window.__state({idle: true})"); pg.wait_for_timeout(100)
    T.pull(260)
    check('off' in pg.evaluate("document.getElementById('cpvs').className").split() and 'No volume control' in T.text('cpvn'), "nothing playing: the volume slider is disabled and says why")
    pg.mouse.click(400, 440); pg.wait_for_timeout(450)
    pg.evaluate("window.__state({id: 'a', title: 'Golden Hour', artist: 'Sunday Drive', album: 'Long Light', duration: 200, progress: 50, playing: true, device: 'kitchen', supportsVolume: true, volume: 30})"); pg.wait_for_timeout(300)
    pg.evaluate("window.__t += 1000"); pg.wait_for_timeout(300)
    T.pull(260)
    check(T.text('cpvv') == '30%', "playing: the slider shows the current volume")
    T.drag('cpvs', 0.8)
    check(['vol', 80] in T.calls() and T.text('cpvv') == '80%', "dragging it sets the volume (the same one as the Now Playing slider)")
    check(pg.evaluate("document.getElementById('vpct').textContent").startswith('80'), "and the Now Playing slider follows")
    pg.close()

    # ---- tiles ----
    pg = load("time=12:00"); T = tools(pg)
    T.pull(260)
    check([x for x in T.tile('wake')[0].split() if x == 'on'] == [], "wake word starts off")
    T.click('wake')
    check(['wake', True] in T.calls() and 'on' in T.tile('wake')[0].split(), "the wake word tile turns it on and lights up")
    T.click('wake')
    check(['wake', False] in T.calls() and 'on' not in T.tile('wake')[0].split(), "and off again")
    check(pg.evaluate("document.documentElement.getAttribute('data-theme')") == 'day' and 'Day' in T.tile('theme')[1], "midday: the day look, tile says Day")
    T.click('theme')
    check(pg.evaluate("document.documentElement.getAttribute('data-theme')") == 'night' and 'Night' in T.tile('theme')[1] and 'locked' in T.tile('theme')[1], "the day/night tile forces night")
    T.click('theme')
    check(pg.evaluate("document.documentElement.getAttribute('data-theme')") == 'day' and 'auto' in T.tile('theme')[1], "a second tap returns to automatic")
    T.click('theme')
    pg.evaluate("window.__tick('20:30:00')"); pg.wait_for_timeout(1300)
    check(pg.evaluate("document.documentElement.getAttribute('data-theme')") == 'night' and 'locked' not in T.tile('theme')[1], "a forced look ends at the next sunrise/sunset (here the fixed 20:00 fallback)")
    T.click('tint')
    check(pg.evaluate("document.documentElement.getAttribute('data-tint')") == 'amber' and ['tint', 'amber'] in T.calls(), "the night colour tile switches to amber and tells the shell")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "panel-night-amber.png"))
    T.click('tint')
    check(pg.evaluate("document.documentElement.getAttribute('data-tint')") == 'white', "and back to white")
    check('off' in T.tile('mic')[0].split() and 'no Mac' in T.tile('mic')[1], "without a docked Mac the mic tile is greyed out")
    T.click('upd')
    check(['upd'] in T.calls() and 'Checking' in T.text('cpnote'), "the updates tile asks the shell to check and says so")
    pg.wait_for_timeout(2800)
    check(T.text('cpnote') == 'UPDATER idle (v43)', "then shows the updater's status line")
    T.click('log'); pg.wait_for_timeout(400)
    check(T.closed() and pg.evaluate("document.getElementById('logview').className") == 'open', "the log tile closes the panel and opens the log view")
    pg.close()

    # ---- the docked Mac's mic ----
    pg = load("time=12:00", deck=True); T = tools(pg)
    state = {'type': 'state', 'mac': 'personal', 'docked': True, 'dockedSince': NOW - 100, 'actions': ALL, 'ssh': [], 'podcasts': [], 'micMuted': False, 'online': True, 'ts': NOW}
    pg.evaluate("o => window.__deck(o)", state); pg.wait_for_timeout(100)
    T.pull(260)
    check('off' not in T.tile('mic')[0].split() and 'Personal' in T.tile('mic')[1], "with a docked Mac the mic tile is live and names it")
    T.click('mic')
    check(['deck', 'personal', 'mic_toggle', ''] in T.calls(), "tapping it sends mic_toggle to that Mac")
    pg.evaluate("o => window.__deck(o)", dict(state, micMuted=True, ts=NOW + 1)); pg.wait_for_timeout(1300)
    check('on' in T.tile('mic')[0].split() and 'Mic muted' in T.tile('mic')[1], "when the Mac's mic is muted the tile lights up and says so")
    if SHOTS: pg.screenshot(path=os.path.join(PREVIEW, "panel-mic-muted-day.png"))
    pg.close()

    # ---- wifi line, idle close ----
    pg = load("time=12:00"); T = tools(pg)
    T.pull(260)
    pg.evaluate("window.__wifi = {up: false}"); T.advance(4000, 1400)
    check(T.text('cpwifi') == 'Wi-Fi offline' and pg.evaluate("document.querySelectorAll('#cpwifi rect[opacity=\"1\"]').length") == 0, "Wi-Fi down: the line says offline with no bars")
    pg.evaluate("window.__wifi = {up: true, ssid: 'Other Net', level: 4, rssi: -40}"); T.advance(4000, 1400)
    check(T.text('cpwifi') == 'Other Net' and pg.evaluate("document.querySelectorAll('#cpwifi rect[opacity=\"1\"]').length") == 4, "back up on another network: its name and four bars")
    T.advance(30000, 1500)
    check(T.closed(), "left alone for 25 seconds the panel closes itself")
    pg.close()

    # ---- regression: the device list rows carry their icon (v43 showed "[object Object]" because two things were both called ICON) ----
    pg = load("page=now&theme=day&time=12:00&frozen=1&sheet=1"); pg.wait_for_timeout(300)
    pg.evaluate("window.__devices([{id: 'd1', n: 'Kitchen', t: 'Speaker', v: true, sel: true}, {id: 'd2', n: 'Living room TV', t: 'TV', v: true}, {id: 'd3', n: 'Phone', t: 'Smartphone', v: false}])")
    pg.wait_for_timeout(200)
    rows = pg.evaluate("document.getElementById('devlist').innerHTML")
    check("[object" not in rows and rows.count("<svg") >= 3, "the Play on list rows have their device icon and no stray '[object Object]'")
    pg.close()

    # ---- looks: Classic by default, a chooser with previews in the panel, remembered by the shell ----
    pg = load("time=12:00&page=clock&frozen=1"); T = tools(pg)
    de = lambda a: pg.evaluate("document.documentElement.getAttribute('%s')" % a)
    T.pull(260)
    check(de('data-style') is None and de('data-fx') is None and 'Classic' in T.tile('style')[1], "default: Classic (no data-style) and the Style tile says so")
    T.click('style'); pg.wait_for_timeout(250)
    check(pg.evaluate("document.getElementById('stsheet').className") == 'open' and T.closed(), "the Style tile closes the panel and opens the chooser")
    cards = pg.evaluate("Array.from(document.querySelectorAll('.stc')).map(e => [e.getAttribute('data-s'), e.className.indexOf('sel') >= 0, e.querySelector('img').naturalWidth])")
    check([c[0] for c in cards] == ['classic', 'aurora', 'prism', 'obsidian'] and cards[0][1] and not any(c[1] for c in cards[1:]), "four looks, Classic selected")
    check(all(c[2] > 0 for c in cards), "every look has a loading preview picture")
    pg.click("[data-s=aurora]"); pg.wait_for_timeout(600)
    check(de('data-style') == 'aurora' and ['style', 'aurora', ''] in T.calls() and pg.evaluate("document.getElementById('stsheet').className") == '', "choosing Aurora applies it, tells the shell and closes the chooser")
    T.pull(260)
    check('Aurora' in T.tile('style')[1], "the tile now says Aurora")
    check(pg.evaluate("getComputedStyle(document.querySelector('.cpt')).backdropFilter") != 'none', "Aurora uses the blurred glass")
    T.click('style'); pg.wait_for_timeout(250)
    pg.click("#stfx"); pg.wait_for_timeout(150)
    check(de('data-fx') == 'lite' and ['style', 'aurora', 'lite'] in T.calls() and 'On' in T.text('stfx'), "Reduce effects switches to flat glass and is saved")
    T.pull(260)
    check(pg.evaluate("getComputedStyle(document.querySelector('.cpt')).backdropFilter") == 'none', "with reduced effects there is no backdrop blur")
    pg.mouse.click(400, 440); pg.wait_for_timeout(300)
    pg.evaluate("document.getElementById('stsheet').className = 'open'"); pg.mouse.click(5, 5); pg.wait_for_timeout(200)
    check(pg.evaluate("document.getElementById('stsheet').className") == '', "tapping outside the chooser closes it")
    check(not errs, "no page errors %s" % errs)
    pg.close()
    for st in ('aurora', 'prism', 'obsidian'):
        for look in ('day', 'night'):
            pg = load("time=%s&page=%s&frozen=1&theme=%s" % ('12:00' if look == 'day' else '23:00', 'now', look), init="window.__style = '%s'; window.__fx = 'lite';" % st); pg.wait_for_timeout(300)
            check(pg.evaluate("document.documentElement.getAttribute('data-style')") == st and pg.evaluate("document.documentElement.getAttribute('data-fx')") == 'lite', "%s/%s: the saved look and reduced effects are restored at start" % (st, look))
            pg.close()
    pg = load("time=12:00&page=clock&frozen=1", init="window.__style = 'sepia';")
    check(pg.evaluate("document.documentElement.getAttribute('data-style')") is None, "an unknown saved look falls back to Classic")
    pg.close()
    pg = load("time=12:00&page=clock&frozen=1&face=ring&style=prism"); pg.wait_for_timeout(300)
    check("url(#gRing)" in pg.evaluate("getComputedStyle(document.getElementById('rgarc')).stroke") or "gRing" in pg.evaluate("getComputedStyle(document.getElementById('rgarc')).stroke"), "the ring face gets the Prism gradient stroke")
    pg.close()

    # ---- the panel does not open over an overlay ----
    pg = load("time=12:00&page=clock"); T = tools(pg)
    pg.mouse.move(400, 100); pg.mouse.down(); pg.wait_for_timeout(1700); pg.mouse.up()     # (no overlay here) just proves nothing odd happens on a long press
    check(not errs, "no page errors %s" % errs)
    pg.close()

print("RESULT: " + ("all checks passed" if not fails else "%d FAILED" % len(fails)))
sys.exit(1 if fails else 0)
