#!/usr/bin/env python3
"""Headless-browser check of the page logic in index.html: the lyrics page rule (only while music plays, 1 minute grace after
a pause), the up-next box (last 10 seconds), the queue button and sheet, and swiping past a hidden page.
Uses a fake clock and a fake `Android` bridge, so it needs no device and no network.
    pip install playwright && python3 apps/clock-ui/tests/test_pages.py
"""
import glob, os, sys
from playwright.sync_api import sync_playwright

UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
INIT = """
window.__t = Date.now(); Date.now = () => window.__t;
window.__calls = {rq: 0};
window.Android = {isNative: true, tz: () => '', setNight(n){ (window.__nights = window.__nights || []).push(n); }, focusSave(j){ (window.__saved = window.__saved || []).push(j); }, focusLoad: () => window.__focusLoad || '', beat(){}, cmd(){}, seek(){}, volume(){}, transfer(){}, refreshDevices(){},
  refreshQueue(){ window.__calls.rq++; }, wakeOn: () => !!window.__wakeOn, wakeToggle(){ window.__wakeOn = !window.__wakeOn; return window.__wakeOn; }, podcastPlay(id){ (window.__v = window.__v || []).push('pplay:' + id); }, podcasts: () => window.__podJson || '', podcastsRefresh(){ window.__podRefresh = (window.__podRefresh || 0) + 1; }, voiceAvailable: () => true, voiceStart(){ (window.__v = window.__v || []).push('start'); }, voiceSend(t){ (window.__v = window.__v || []).push('send:' + t); }, voiceCancel(){ (window.__v = window.__v || []).push('cancel'); }, weather: () => '', speakerLog: () => '', checkUpdate(){}, micTest(){}, micLoop(){}};
"""
Q = [{'id': 'n1', 'title': 'Midnight City', 'artist': 'M83', 'album': 'Hurry Up', 'artUrl': ''},
     {'id': 'n2', 'title': 'Fern', 'artist': 'Quiet Garden', 'album': 'Moss', 'artUrl': ''}]
fails = []

def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        fails.append(msg)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []

    def load(query=""):
        pg = b.new_page(viewport={"width": 800, "height": 480})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script(INIT)
        pg.goto("file://" + UI + "/index.html?" + ("" if "theme=" in query else "theme=day") + query)
        pg.wait_for_timeout(400)
        return pg

    def helpers(pg):
        def state(**kw):
            d = dict(id='a', title='Golden Hour', artist='Sunday Drive', album='Long Light', duration=200, progress=50, playing=True,
                     device='kitchen', supportsVolume=True, volume=30)
            d.update(kw)
            pg.evaluate("o => window.__state(o)", d)
            pg.wait_for_timeout(80)
        return state

    pg = load(); state = helpers(pg)
    dots = lambda: pg.evaluate("document.getElementById('dots').children.length")
    lyr = lambda: pg.evaluate("getComputedStyle(document.getElementById('p2')).display")
    cls = lambda i: pg.evaluate("document.getElementById('%s').className" % i)
    text = lambda i: pg.evaluate("document.getElementById('%s').textContent" % i)
    def advance(ms):
        pg.evaluate("ms => { window.__t += ms; }", ms)
        pg.wait_for_timeout(1300)

    pg.evaluate("window.__state({idle:true})"); pg.wait_for_timeout(100)
    nowp = lambda: pg.evaluate("getComputedStyle(document.getElementById('p1')).display")
    check(dots() == 3 and lyr() == 'none' and nowp() == 'none', "idle: no Now playing page and no lyrics page, 3 dots (clock, focus, weather)")
    state()
    check(dots() == 5 and lyr() != 'none' and nowp() != 'none', "playing: Now playing and lyrics pages appear, 5 dots")
    check(cls('qbtn') == '' and cls('upnext') == '', "no queue yet: no queue button, no box")
    pg.evaluate("q => window.__queue('a', q)", Q)
    check(cls('qbtn') == 'on' and cls('devbtn') == 'narrow', "queue arrived: queue button shows, device button narrows")
    pg.evaluate("q => window.__queue('other', q)", [{'id': 'bad', 'title': 'Stale', 'artist': 'X', 'album': ''}])
    check(text('untitle') != 'Stale', "a queue for another song is ignored")
    check(cls('upnext') == '', "150 s left: box hidden")
    state(progress=189.5)
    check(cls('upnext') == '', "10.5 s left: box not yet")
    state(progress=191)
    check(cls('upnext') == 'on', "9 s left: box shows")
    check(text('untitle') == 'Midnight City' and text('unartist') == 'M83', "box names the next song and artist")
    w = float(pg.evaluate("parseFloat(document.getElementById('unfill').style.width)"))
    check(80 <= w <= 100, "countdown line at about %.0f%% (9 s of 10 left)" % w)
    state(progress=170)
    check(cls('upnext') == '', "seek back to 30 s left: box goes")
    state(progress=192, playing=False)
    check(cls('upnext') == 'on', "paused with 8 s left: box stays")
    check(lyr() != 'none' and nowp() != 'none', "just paused: both player pages still there")
    advance(30000); check(lyr() != 'none' and nowp() != 'none' and dots() == 5, "30 s after the pause: both pages still there (1 minute grace)")
    advance(31000); check(lyr() == 'none' and nowp() == 'none' and dots() == 3, "61 s after the pause: Now playing and lyrics pages gone, 3 dots")
    state(progress=192, playing=True)
    check(lyr() != 'none' and nowp() != 'none' and dots() == 5, "playing again: both pages back")
    state(id='b', progress=1, duration=180)
    check(cls('qbtn') == '' and cls('upnext') == '', "new song: old queue forgotten, button and box off")
    pg.evaluate("q => window.__queue('b', q)", Q); pg.wait_for_timeout(50)
    pg.click('#qbtn'); pg.wait_for_timeout(100)
    check(cls('qsheet') == 'open' and pg.evaluate("window.__calls.rq") == 1, "queue button opens the sheet and asks for a fresh queue")
    check(pg.evaluate("document.querySelectorAll('#qlist .qr').length") == 2, "sheet lists the 2 queued songs")
    pg.mouse.click(10, 10); pg.wait_for_timeout(100)
    check(cls('qsheet') == '', "tapping outside closes the sheet")
    pg.close()

    # swiping: idle there is no player page (clock, focus, weather); while playing Now playing and lyrics sit after the clock
    def swipe(pg, dx):
        x0 = 600 if dx < 0 else 200
        # y = 100 is the title area; the progress bar, volume and buttons are no-swipe zones on purpose
        pg.mouse.move(x0, 100); pg.mouse.down(); pg.mouse.move(x0 + dx, 105, steps=6); pg.mouse.up(); pg.wait_for_timeout(500)
    tr = lambda pg: pg.evaluate("document.getElementById('track').style.transform")
    pg = load("&page=now"); pg.evaluate("window.__state({idle:true})"); pg.wait_for_timeout(100)
    check(tr(pg) == 'translateX(0px)', "idle, asked for Now playing: it does not exist, so the clock page shows (got %s)" % tr(pg))
    swipe(pg, -350)
    check(tr(pg) == 'translateX(-800px)', "swipe left lands on Focus (got %s)" % tr(pg))
    swipe(pg, -350)
    check(tr(pg) == 'translateX(-1600px)', "another swipe left lands on Weather, the last page (got %s)" % tr(pg))
    swipe(pg, 350); swipe(pg, 350)
    check(tr(pg) == 'translateX(0px)', "two swipes right come back to the clock (got %s)" % tr(pg))
    pg.close()

    # while playing, a start from the clock page jumps to Now playing; left reaches the lyrics page; when the music stops it goes to the clock
    pg = load(); state = helpers(pg); state()
    check(tr(pg) == 'translateX(-800px)', "music starts while on the clock page: jumps to Now playing, slot 1 (got %s)" % tr(pg))
    swipe(pg, -350)
    check(tr(pg) == 'translateX(-1600px)', "swipe left reaches the lyrics page (got %s)" % tr(pg))
    pg.evaluate("window.__state({idle:true})"); pg.wait_for_timeout(700)
    check(tr(pg) == 'translateX(0px)', "music stops while on lyrics: both pages go, back on the clock (got %s)" % tr(pg))
    pg.close()
    # paused while looking at Now playing: held for a minute, then the page goes and the clock shows (open sheets close)
    pg = load(); state = helpers(pg); state(); pg.wait_for_timeout(300); state(playing=False)
    def adv2(ms): pg.evaluate("ms => { window.__t += ms; }", ms); pg.wait_for_timeout(1300)
    adv2(40000); check(tr(pg) == 'translateX(-800px)', "paused 40 s: still on Now playing (got %s)" % tr(pg))
    pg.click('#devbtn'); pg.wait_for_timeout(150)
    adv2(25000); check(tr(pg) == 'translateX(0px)' and pg.evaluate("document.getElementById('sheet').className") == '', "paused 65 s: the pages go, the clock shows, the device list is closed (got %s)" % tr(pg))
    pg.close()
    # music starts while on the weather page: stays there (the pages appear before it)
    pg = load(); state = helpers(pg); swipe(pg, -350); swipe(pg, -350); state(); pg.wait_for_timeout(300)
    check(tr(pg) == 'translateX(-3200px)', "music starts while on weather: stays on weather, now slot 4 (got %s)" % tr(pg))
    pg.close()
    # ---- weather: strip, rain alert (counts down, goes stale), page contents
    pg = load("&page=clock"); state = helpers(pg)
    def weather(rain, age_min=0, code=2):
        days = [{'date': '2026-10-%02d' % (1 + i), 'code': 2, 'hi': 17.0 - i, 'lo': 9.0, 'rain': 20} for i in range(8)]
        hours = [{'h': (11 + i) % 24, 't': 14.0 + i * 0.1, 'p': 10 * i} for i in range(12)]
        pg.evaluate("w => { w.at = Date.now() - %d * 60000; window.__weather(w); }" % age_min,
                    {'place': 'Home', 't': 14.2, 'feels': 12.1, 'code': code, 'day': True, 'wind': 11, 'dir': 'NW', 'days': days, 'hours': hours,
                     'sun': {'rise': '06:58', 'set': '18:10'}, 'rain': rain})
        pg.wait_for_timeout(60)
    weather({'state': 'none'})
    check(cls('wxt') == '' and cls('wxrain') == '' and 'Partly cloudy' in text('wxl') and 'H 17°' in text('wxl'), "no rain: normal strip (condition, high and low), no animation")
    check(len(pg.query_selector_all('#wweek .wk')) == 7, "7-day strip: 7 columns (tomorrow to a week ahead)")
    check(len(pg.query_selector_all('#wchart rect')) == 12, "12-hour chart: 12 bars")
    check('06:58' in text('wsun') and '18:10' in text('wsun'), "sunrise and sunset shown")
    weather({'state': 'soon', 'startMin': 25, 'word': 'Heavy', 'peakAt': '4 pm', 'peakP': 90})
    check(cls('wxt') == 'alert' and cls('wxrain') == 'on' and text('wxl').startswith('Rain in 25 minutes') and 'Heavy at 4 pm · 90%' in text('wxl'), "rain soon: alert text and animation on (got %r)" % text('wxl'))
    box = pg.evaluate("(() => { const r = document.getElementById('wxrain').getBoundingClientRect(), c = document.querySelector('#wxicon svg').getBoundingClientRect(); return [r.top, r.bottom, c.top, c.bottom, document.getElementById('wxdeg').getBoundingClientRect().top]; })()")
    check(abs(box[1] - 92) <= 1, "drops stop at the top of the flip tiles (box bottom %.1f, tiles start at 92)" % box[1])
    check(box[0] <= box[2] + (box[3] - box[2]) * 14.9 / 24 + 2 and box[0] >= box[2] + (box[3] - box[2]) * 14.9 / 24 - 6, "drops start at the base of the cloud (box top %.1f, cloud base about %.1f)" % (box[0], box[2] + (box[3] - box[2]) * 14.9 / 24))
    weather({'state': 'soon', 'startMin': 25, 'word': 'Heavy', 'peakAt': '4 pm', 'peakP': 90}, age_min=10)
    check(text('wxl').startswith('Rain in 15 minutes'), "10 minutes after the fetch it counts down to 15 minutes (got %r)" % text('wxl'))
    weather({'state': 'soon', 'startMin': 25, 'word': 'Heavy', 'peakAt': '4 pm', 'peakP': 90}, age_min=24)
    check(text('wxl').startswith('Raining now'), "past the start time it says raining now (got %r)" % text('wxl'))
    weather({'state': 'soon', 'startMin': 25, 'word': 'Heavy', 'peakAt': '4 pm', 'peakP': 90}, age_min=31)
    check(cls('wxt') == '' and cls('wxrain') == '' and 'Partly cloudy' in text('wxl'), "forecast older than 30 minutes: no alert, back to the normal strip")
    weather({'state': 'now', 'endsAt': '3 am'}, code=63)
    check(cls('wxrain') == 'on' and text('wxl').startswith('Raining now') and 'Easing around 3 am' in text('wxl'), "raining now: alert with the easing time (got %r)" % text('wxl'))
    weather({'state': 'now', 'endsAt': ''}, code=63)
    check('Not easing for hours' in text('wxl'), "raining with no end in sight (got %r)" % text('wxl'))
    weather({'state': 'none'}, age_min=181)
    check(cls('wx') == '' and cls('p3').endswith('nodata') and 'out of date' in text('wnone'), "weather older than 3 hours: hidden, page says out of date")
    pg.close()
    # ---- clock faces: long-press cycles flip -> light -> ring -> flip and tells the shell; a swipe or a press on the date does not
    pg = load("&page=clock&time=10:42:36&frozen=1")
    pg.evaluate("window.__saved = []; Android.setFace = f => window.__saved.push(f); Android.face = () => 'flip'")
    face = lambda: pg.evaluate("document.documentElement.getAttribute('data-face')")
    check(face() == 'flip', "default face is the flip clock")
    check(pg.evaluate("document.getElementById('lth').textContent + ':' + document.getElementById('ltm').textContent + ' ' + document.getElementById('rgt').textContent") == "10:42 10:42", "light and ring faces carry the time")
    def hold(x, y, ms=950):
        pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(ms); pg.mouse.up(); pg.wait_for_timeout(450)
    hold(400, 200); check(face() == 'light', "long-press the clock: light (got %s)" % face())
    hold(400, 200); check(face() == 'ring', "long-press again: ring (got %s)" % face())
    hold(400, 200); check(face() == 'flip', "long-press again: back to flip (got %s)" % face())
    check(pg.evaluate("window.__saved") == ['light', 'ring', 'flip'], "each change was handed to the shell (got %s)" % pg.evaluate("window.__saved"))
    hold(400, 200, 300); check(face() == 'flip', "a short press changes nothing")
    pg.mouse.move(300, 200); pg.mouse.down(); pg.mouse.move(380, 205, steps=4); pg.wait_for_timeout(950); pg.mouse.up(); pg.wait_for_timeout(450)
    check(face() == 'flip', "pressing and dragging (a swipe) changes nothing")
    hold(400, 385); check(face() == 'flip', "a long press on the date does not change the face")
    pg.evaluate("window.__face('ring', 'amber')")
    check(face() == 'ring' and pg.evaluate("document.documentElement.getAttribute('data-tint')") == 'amber', "the shell can set face and night colour (adb)")
    pg.evaluate("window.__face('nonsense', 'purple')")
    check(face() == 'ring' and pg.evaluate("document.documentElement.getAttribute('data-tint')") == 'amber', "unknown values are ignored")
    pg.close()
    pg = load("page=clock&time=10:42:36&frozen=1&face=ring&theme=night&tint=amber")
    col = pg.evaluate("getComputedStyle(document.getElementById('rgt')).color")
    check(col == 'rgb(192, 115, 28)', "night + amber: the digits are amber (got %s)" % col)
    pg.close(); pg = load("page=clock&time=10:42:36&frozen=1&face=ring&theme=day&tint=amber")
    col = pg.evaluate("getComputedStyle(document.getElementById('rgt')).color")
    check(col == 'rgb(0, 0, 0)', "day ignores the amber setting (got %s)" % col)
    # Light's numerals are placed below the rain drops (which end at y = 92); the glyph position itself is checked from the preview image
    pg.close(); pg = load("&page=clock&time=10:42:36&frozen=1&face=light&rain=soon")
    check(pg.evaluate("getComputedStyle(document.getElementById('lt')).top") == '56px', "light face numerals sit at top 56 px")
    pg.close()

    # ---- night follows sunset and sunrise (sun times from the weather), else the fixed 20:00 - 07:00
    def theme_at(hhmm, sun=None, age_h=0):
        # no theme= in the query, so the clock decides; the fake clock is the page's own time override
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.add_init_script(INIT)
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto("file://" + UI + "/index.html?page=clock&time=%s:00&frozen=1" % hhmm); pg.wait_for_timeout(300)
        if sun:
            pg.evaluate("o => window.__weather(o)", {'at': pg.evaluate("Date.now()") - int(age_h * 3600000), 'place': '', 't': 14, 'feels': 12, 'code': 2, 'day': True, 'wind': 5, 'dir': 'N',
                                                      'days': [{'date': '2026-10-01', 'code': 2, 'hi': 17, 'lo': 9, 'rain': 0}], 'hours': [], 'sun': {'rise': sun[0], 'set': sun[1]}, 'rain': {'state': 'none'}})
            pg.wait_for_timeout(100)
        t = pg.evaluate("document.documentElement.getAttribute('data-theme')"); pg.close(); return t
    SUN = ('06:58', '18:10')
    check(theme_at('17:30', SUN) == 'day', "17:30, sunset 18:10: day")
    check(theme_at('18:15', SUN) == 'night', "18:15, after sunset 18:10: night (the old fixed rule would still say day)")
    check(theme_at('23:50', SUN) == 'night', "23:50: night")
    check(theme_at('06:30', SUN) == 'night', "06:30, before sunrise 06:58: night")
    check(theme_at('07:10', SUN) == 'day', "07:10, after sunrise: day (the old fixed rule would say day from 07:00 too)")
    check(theme_at('16:20', ('07:45', '15:55')) == 'night', "winter: sunset 15:55, at 16:20 it is night")
    check(theme_at('18:15') == 'day' and theme_at('20:30') == 'night' and theme_at('06:30') == 'night', "no sun times: the fixed hours apply (18:15 day, 20:30 night, 06:30 night)")
    check(theme_at('18:15', SUN, age_h=40) == 'day', "sun times older than 36 hours are not trusted: fixed hours")

    # ---- focus timer (silent): presets, ring, pause, finish, brightness, restore
    def fpage(extra="", theme="night", pre=""):
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.add_init_script(INIT)
        if pre: pg.add_init_script(pre)
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto("file://" + UI + "/index.html?page=focus&theme=%s%s" % (theme, extra)); pg.wait_for_timeout(400)
        return pg
    pg = fpage()
    g = lambda i: pg.evaluate("document.getElementById('%s').textContent" % i)
    pcls = lambda: pg.evaluate("document.getElementById('pf').className")
    chip = lambda: (pg.evaluate("document.getElementById('fchip').className"), g('fchipt'))
    def adv(ms):
        pg.evaluate("ms => { window.__t += ms; }", ms); pg.wait_for_timeout(1300)
    nights = lambda: pg.evaluate("window.__nights || []")
    check(len(pg.query_selector_all('#fpre .fp')) == 8, "focus page: 8 presets")
    check([int(x) for x in pg.evaluate("Array.from(document.querySelectorAll('#fpre .fp')).map(e => e.dataset.m)")] == [2, 5, 10, 15, 20, 30, 45, 60], "presets are 2, 5, 10, 15, 20, 30, 45, 60 minutes")
    check(pcls().endswith('st-idle') and chip()[0] == '', "idle: presets showing, no chip on the clock page")
    pg.click('.fp[data-m="5"]'); pg.wait_for_timeout(100)
    check(pcls().endswith('st-run') and g('ftime') == '05:00' and 'of 5 min' in g('fof'), "tap 5: running, 05:00 of 5 min (got %s, %s)" % (pcls(), g('ftime')))
    check(chip() == ('on', 'Focus 05:00'), "the clock page chip appears: %s" % (chip(),))
    saved = pg.evaluate("JSON.parse(window.__saved[window.__saved.length - 1])")
    check(saved['state'] == 'run' and saved['total'] == 300 and saved['last'] == 5, "the shell is told (state run, 300 s, last 5)")
    adv(10000); check(g('ftime') == '04:50', "10 s later: 04:50 (got %s)" % g('ftime'))
    pg.click('#fpause'); pg.wait_for_timeout(100)
    check(pcls().endswith('st-pause') and g('fpause') == 'Resume' and chip() == ('on', 'Focus paused 04:50'), "pause: paused, button says Resume, chip says paused")
    adv(120000); check(g('ftime') == '04:50', "2 minutes paused: still 04:50")
    pg.click('#fpause'); pg.wait_for_timeout(100); check(pcls().endswith('st-run'), "resume: running again")
    check(nights() and nights()[-1] is True, "night theme while running: backlight stays low (setNight true)")
    adv(289000); check(pcls().endswith('st-run') and g('ftime') == '00:01', "1 s left (got %s)" % g('ftime'))
    adv(2000)
    check(pcls().endswith('st-done') and g('fdsub') == '5 minutes' and chip() == ('on', 'Time is up'), "time is up: finished screen and chip (got %s)" % pcls())
    check(tr(pg) == 'translateX(-800px)', "it moved to the Focus page by itself (got %s)" % tr(pg))
    check(nights()[-1] is False, "finished at night: backlight brought up (setNight false)")
    adv(70000); check(pcls().endswith('st-done') and tr(pg) == 'translateX(-800px)', "70 s with no touch: the finished screen stays")
    pg.click('#fagain'); pg.wait_for_timeout(100)
    check(pcls().endswith('st-run') and g('ftime') == '05:00' and nights()[-1] is True, "Again: 05:00 again and the backlight is low again")
    pg.click('#fstop'); pg.wait_for_timeout(100)
    check(pcls().endswith('st-idle') and chip()[0] == '', "Stop: back to the presets, chip gone")
    pg.click('.fp[data-m="2"]'); pg.wait_for_timeout(100); adv(125000)
    check(pcls().endswith('st-done'), "2 minute preset finishes")
    pg.click('#fdone-btn'); pg.wait_for_timeout(500)
    check(pcls().endswith('st-idle') and tr(pg) == 'translateX(0px)' and nights()[-1] is True, "Done: idle, back on the clock page, backlight low (got %s)" % tr(pg))
    pg.click('.fp[data-m="2"]'); pg.wait_for_timeout(100)
    pg.evaluate("document.getElementById('fchip').click()"); pg.wait_for_timeout(500)
    check(tr(pg) == 'translateX(-800px)', "tapping the chip opens the Focus page (got %s)" % tr(pg))
    adv(125000); adv(601000)
    check(pcls().endswith('st-idle') and nights()[-1] is True, "nobody touched the finished screen for 10 minutes: it clears and the backlight goes low")
    pg.close()
    # restore after a restart or update
    run = "window.__focusLoad = JSON.stringify({state:'run', total:1200, endAt: window.__t + 754000, left:0, last:20, doneAt:0});"
    pg = fpage(pre=run); g = lambda i: pg.evaluate("document.getElementById('%s').textContent" % i)
    check(pg.evaluate("document.getElementById('pf').className").endswith('st-run') and g('ftime') == '12:34', "restart in the middle of a timer: keeps counting (got %s)" % g('ftime'))
    pg.close()
    late = "window.__focusLoad = JSON.stringify({state:'run', total:1200, endAt: window.__t - 60000, left:0, last:20, doneAt:0});"
    pg = fpage(pre=late)
    check(pg.evaluate("document.getElementById('pf').className").endswith('st-done'), "restart after the end time: shows the finished screen")
    pg.close()
    paused = "window.__focusLoad = JSON.stringify({state:'pause', total:1200, endAt:0, left:301, last:20, doneAt:0});"
    pg = fpage(pre=paused)
    check(pg.evaluate("document.getElementById('ftime').textContent") == '05:01' and pg.evaluate("document.getElementById('pf').className").endswith('st-pause'), "a paused timer is restored paused")
    pg.close()
    # voice to Alfred: mic -> listening -> thinking -> I heard (sends itself after 4 s) / cancel / sent / errors
    pg = load(); cls = lambda i: pg.evaluate("document.getElementById('%s').className" % i); v = lambda: pg.evaluate("window.__v||[]")
    txt = lambda i: pg.evaluate("document.getElementById('%s').textContent" % i)
    check(pg.evaluate("getComputedStyle(document.getElementById('micbtn')).display") == 'flex', "mic button shows when the shell offers voice")
    pg.click('#micbtn'); check(v() == ['start'] and 'open' in cls('voice'), "mic tap opens the overlay and starts listening")
    pg.evaluate("window.__voice('listening','')"); check(txt('vstate') == 'listening', "listening state")
    pg.evaluate("window.__voice('thinking','')"); check(txt('vstate') == 'thinking', "thinking state")
    pg.evaluate("window.__voice('heard','buy milk tomorrow')")
    check('confirm' in cls('voice') and txt('vtext') == 'buy milk tomorrow' and 'sending' in txt('vhint'), "I heard shows the text with the 4 s countdown")
    pg.evaluate("window.__t += 3500"); pg.wait_for_timeout(3600); check(v() == ['start'], "nothing sent before 4 s")
    pg.wait_for_timeout(700); check(v() == ['start', 'send:buy milk tomorrow'], "sent automatically after 4 s (got %s)" % v())
    pg.evaluate("window.__voice('sent','')"); check('sent' in cls('voice') and txt('vstate') == 'sent to Alfred', "sent confirmation")
    pg.wait_for_timeout(2700); check(cls('voice') == '', "overlay closes after the confirmation")
    pg.close()
    pg = load(); v = lambda: pg.evaluate("window.__v||[]")
    pg.click('#micbtn'); pg.evaluate("window.__voice('heard','call the plumber')")
    pg.click('#voice', position={'x': 100, 'y': 300}); pg.wait_for_timeout(4500)
    check(v() == ['start', 'cancel'] and pg.evaluate("document.getElementById('voice').className") == '', "tap during the countdown cancels, nothing is sent")
    check(pg.evaluate("document.getElementById('vsend')") is None, "no Send now button (the 4 s countdown is the only way to send)")
    pg.evaluate("window.__voice('error','The Dell is not reachable')")
    check(pg.evaluate("document.getElementById('vtext').textContent") == 'The Dell is not reachable', "error text is shown (Dell off)")
    pg.close()
    # wake word: long-press the mic toggles it (and does not start a recording); the dot shows while armed
    pg = load(); v = lambda: pg.evaluate("window.__v||[]")
    box = pg.locator('#micbtn').bounding_box(); cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
    pg.mouse.move(cx, cy); pg.mouse.down(); pg.wait_for_timeout(1200); pg.mouse.up(); pg.wait_for_timeout(100)
    check(pg.evaluate("window.__wakeOn") is True and v() == [] and pg.evaluate("document.getElementById('voice').className") == '', "long-press on the mic turns the wake word on and does not start a recording")
    check('Wake word on' in pg.evaluate("document.getElementById('wtoast').textContent"), "a toast says the wake word is on")
    pg.evaluate("window.__wake(true)"); check(pg.evaluate("document.getElementById('wakedot').className") == 'on', "listening dot shows while armed")
    pg.evaluate("window.__wake(false)"); check(pg.evaluate("document.getElementById('wakedot').className") == '', "dot hides while a voice session runs")
    pg.mouse.move(cx, cy); pg.mouse.down(); pg.wait_for_timeout(1200); pg.mouse.up(); pg.wait_for_timeout(100)
    check(pg.evaluate("window.__wakeOn") is False, "second long-press turns it off")
    pg.click('#micbtn'); check(v() == ['start'], "a normal tap still starts a recording")
    pg.close()
    # podcast player: the Now playing page behaves like Spotify's, with back 15 / forward 30, no lyrics page, queue rows that play
    pg = load()
    pg.evaluate("window.__state({id:'pc:a', title:'Long Episode', artist:'Show One', album:'Podcast', duration:3600, progress:1200, playing:true, device:'Smart Clock', supportsVolume:true, volume:60, kind:'podcast'})")
    dots = pg.evaluate("document.getElementById('dots').children.length")
    check('15' in pg.evaluate("document.getElementById('bprev').innerHTML") and '30' in pg.evaluate("document.getElementById('bnext').innerHTML"), "prev/next show back 15 and forward 30 for a podcast")
    check(pg.evaluate("document.getElementById('p2').style.display") == 'none' and dots == 4, "no lyrics page while a podcast plays (dots: clock, now playing, focus, weather)")
    pg.evaluate("window.__queue('pc:a', [{id:'q1', title:'Queued One', artist:'Show Two', album:'', artUrl:''}, {id:'q2', title:'Queued Two', artist:'Show Three', album:'', artUrl:''}])")
    check(pg.evaluate("document.getElementById('qbtn').className") == 'on', "queue button shows for the Pocket Casts Up Next")
    pg.click('#devbtn'); pg.wait_for_timeout(200)
    check(pg.evaluate("document.getElementById('sheet').className") != 'open', "the device list does not open for a podcast")
    pg.click('#qbtn'); pg.wait_for_timeout(300)
    check(pg.evaluate("document.querySelectorAll('#qlist .qr').length") == 2 and pg.evaluate("document.getElementById('qsheet').className") == 'open', "queue sheet lists the next episodes")
    pg.click('#qlist .qr:nth-child(2)'); pg.wait_for_timeout(300)
    check(pg.evaluate("window.__v")[-1] == 'pplay:q2' and pg.evaluate("document.getElementById('qsheet').className") == '', "tapping a queued episode plays it and closes the sheet")
    pg.evaluate("window.__state({idle:true})")
    check('15' not in pg.evaluate("document.getElementById('bprev').innerHTML") and pg.evaluate("document.getElementById('dots').children.length") == 3, "back to idle: normal skip icons again, player pages gone")
    pg.close()
    # the Spotify case still shows the normal controls
    pg = load(); pg.evaluate("window.__state({id:'t1', title:'Song', artist:'Band', album:'LP', duration:200, progress:5, playing:true, device:'kitchen', supportsVolume:true, volume:30})")
    check('15' not in pg.evaluate("document.getElementById('bprev').innerHTML") and pg.evaluate("document.getElementById('p2').style.display") != 'none', "Spotify: normal skip icons and the lyrics page, unchanged")
    pg.close()
    # a podcast playing in another Pocket Casts app: same page, podcast art, title + show + description instead of the controls
    pg = load(); tx = lambda: pg.evaluate("document.getElementById('track').style.transform")
    base = pg.evaluate("document.getElementById('dots').children.length")
    REM = "{id:'pr:e1', title:'Did Andy Burnham just deliver one of the great political speeches?', artist:'The News Agents', album:'', duration:2255, progress:1127, playing:true, device:'Pocket Casts', supportsVolume:false, kind:'remote', desc:'Andy Burnham made a speech.\\n\\nPlus: the polling.'}"
    pg.evaluate("window.__state(" + REM + ")"); pg.wait_for_timeout(500)
    check('-800px' in tx(), "a podcast starts in another app: the clock jumps to the Now playing page by itself")
    hid = lambda i: pg.evaluate("getComputedStyle(document.getElementById('%s')).display" % i)
    check(all(hid(i) == 'none' for i in ('prog', 'ctrl', 'vol', 'devbtn', 'qbtn')), "progress, play buttons, volume, device and queue are hidden")
    check(pg.evaluate("document.getElementById('title').textContent").startswith('Did Andy Burnham') and pg.evaluate("document.getElementById('artist').textContent") == 'The News Agents', "episode title and podcast name shown")
    check(hid('desc') == 'block' and 'Andy Burnham made a speech.' in pg.evaluate("document.getElementById('desc').textContent") and 'Plus: the polling.' in pg.evaluate("document.getElementById('desc').textContent"), "the description is shown")
    check(pg.evaluate("document.getElementById('np').className") == 'remote' and pg.evaluate("document.getElementById('p2').style.display") == 'none' and pg.evaluate("document.getElementById('dots').children.length") == base + 1, "it adds Now playing but no lyrics page")
    pg.evaluate("window.__art('pr:e1', 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')"); pg.wait_for_timeout(200)
    check(pg.evaluate("document.getElementById('artimg').getAttribute('src')") is not None, "the podcast artwork goes where the album art goes")
    pg.evaluate("window.__state({idle:true})")
    check(pg.evaluate("document.getElementById('np').className") == '' and hid('ctrl') != 'none' and pg.evaluate("document.getElementById('desc').textContent") == '', "it stops: controls come back, description clears")
    pg.evaluate("window.__state({id:'t1', title:'Song', artist:'Band', album:'LP', duration:200, progress:5, playing:true, device:'kitchen', supportsVolume:true, volume:30})")
    check(hid('ctrl') != 'none' and pg.evaluate("document.getElementById('desc').textContent") == '' and hid('desc') == 'none', "Spotify afterwards: normal controls, no description")
    pg.close()
    # flights map: the page exists only once the Dell serves aircraft; tap a plane for its card, tap away to go back to the map
    pg = load(); pg.evaluate("window.__state({idle:true})"); pg.wait_for_timeout(100)
    dots = lambda: pg.evaluate("document.getElementById('dots').children.length")
    tr = lambda: pg.evaluate("document.getElementById('track').style.transform")
    advance = lambda ms: (pg.evaluate("ms => { window.__t += ms; }", ms), pg.wait_for_timeout(1300))
    cardon = lambda: pg.evaluate("document.getElementById('flcard').className") == 'on'
    def fl_ac(i, cs, dn_nm, de_nm, **kw):
        import math
        a = {'id': 'hex%d' % i, 'cs': cs, 'lat': 10 + dn_nm / 60.0, 'lon': 10 + de_nm / (60.0 * math.cos(math.radians(10))), 'alt': 3500, 'gnd': False, 'gs': 0, 'trk': 90, 'vr': -700, 'age': 0,
             'type': 'A320', 'reg': 'G-TEST', 'ty': 'Airbus A320', 'air': 'British Airways', 'from': {'iata': 'EDI', 'city': 'Edinburgh'}, 'to': {'iata': 'LHR', 'city': 'London'}}
        a.update(kw); return a
    FD = {'t': 0, 'lat': 10, 'lon': 10, 'nm': 25, 'since': 0, 'ac': [fl_ac(1, 'BAW123', 3, 0), fl_ac(2, 'G-ABCD', 0, -4, type='C172', ty='', air='', **{'from': None, 'to': None}), fl_ac(3, 'FAR999', 15, 0)]}
    check(dots() == 3, "flights: no data from the Dell, no Flights page (3 dots)")
    pg.evaluate("o => window.__flights(o)", FD); pg.wait_for_timeout(200)
    check(dots() == 4 and pg.evaluate("document.getElementById('pfl').style.display") != 'none', "flights: data arrives, the page appears after Weather (4 dots)")
    swipe(pg, -350); swipe(pg, -350); swipe(pg, -350)
    check(tr() == 'translateX(-2400px)', "flights: three swipes left reach the map (got %s)" % tr())
    check('2 aircraft within 10 mi' in pg.evaluate("document.getElementById('fltitle').textContent"), "flights: title counts the aircraft inside the range (got %r)" % pg.evaluate("document.getElementById('fltitle').textContent"))
    advance(600)
    # 10 mi range = 8.69 nm over 186 px: 21.4 px per nm; centre of the map is (400, 236) and the page sits at x = 0 once the track has moved
    pg.mouse.click(400, 236 - int(3 * 21.4)); pg.wait_for_timeout(500)
    check(cardon() and pg.evaluate("document.getElementById('flcs').textContent") == 'BAW123', "flights: tapping a plane opens its card")
    check('Edinburgh' in pg.evaluate("document.getElementById('flroute').textContent") and 'London' in pg.evaluate("document.getElementById('flroute').textContent"), "flights: the card shows origin and destination")
    check(pg.evaluate("document.getElementById('flfacts').textContent").count('ft') == 1 and '3,500' in pg.evaluate("document.getElementById('flfacts').textContent"), "flights: the card shows the height")
    check(pg.evaluate("getComputedStyle(document.getElementById('flranges')).display") == 'none', "flights: range buttons step aside while the card is open")
    pg.mouse.click(700, 420); pg.wait_for_timeout(500)
    check(not cardon(), "flights: tapping the map away from any plane closes the card")
    pg.mouse.click(400 - int(4 * 21.4), 236); pg.wait_for_timeout(300)
    check(cardon() and pg.evaluate("document.getElementById('flcs').textContent") == 'G-ABCD' and 'not known' in pg.evaluate("document.getElementById('flroute').textContent"), "flights: a plane with no route says so")
    pg.mouse.click(700, 420); pg.wait_for_timeout(300)
    pg.click("#flranges button[data-mi='5']"); pg.wait_for_timeout(200)
    check('2 aircraft within 5 mi' in pg.evaluate("document.getElementById('fltitle').textContent") or '1 aircraft within 5 mi' in pg.evaluate("document.getElementById('fltitle').textContent"), "flights: the 5 mile button narrows the range (got %r)" % pg.evaluate("document.getElementById('fltitle').textContent"))
    check(pg.evaluate("document.querySelector('#flranges button.on').getAttribute('data-mi')") == '5', "flights: the chosen range is highlighted")
    # a selected aircraft that leaves the data: the card says so, then goes
    pg.click("#flranges button[data-mi='10']"); pg.mouse.click(400, 236 - int(3 * 21.4)); pg.wait_for_timeout(300)
    FD2 = dict(FD); FD2['ac'] = FD['ac'][1:]
    pg.evaluate("o => window.__flights(o)", FD2); pg.wait_for_timeout(300)
    check(pg.evaluate("document.getElementById('flcs').textContent") == 'Out of range', "flights: the selected aircraft leaves: the card says so")
    advance(5000)
    check(not cardon(), "flights: and the card closes by itself after a few seconds")
    # stale data and the Dell being off
    advance(61000)
    check('out of date' in pg.evaluate("document.getElementById('flnote').textContent"), "flights: no new data for a minute: the map says it is out of date")
    pg.evaluate("window.__flights({down:true})"); pg.wait_for_timeout(300)
    check('not reachable' in pg.evaluate("document.getElementById('flnote').textContent"), "flights: Dell not reachable is said plainly")
    pg.evaluate("o => window.__flights(o)", dict(FD, ac=[])); pg.wait_for_timeout(300)
    check('No aircraft within' in pg.evaluate("document.getElementById('flnote').textContent"), "flights: an empty sky says so")
    pg.evaluate("window.__flights({off:true})"); pg.wait_for_timeout(700)
    check(dots() == 3 and tr() == 'translateX(0px)', "flights: the Dell stops serving flights: the page goes and the display returns to the clock (got %s, %d dots)" % (tr(), dots()))
    pg.close()
    b.close()

check(not errs, "no page errors %s" % errs[:3])
print("RESULT:", "FAILED" if fails else "all checks passed")
sys.exit(1 if fails else 0)
