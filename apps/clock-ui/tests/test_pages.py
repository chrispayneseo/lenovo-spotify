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
window.Android = {isNative: true, tz: () => '', setNight(){}, beat(){}, cmd(){}, seek(){}, volume(){}, transfer(){}, refreshDevices(){},
  refreshQueue(){ window.__calls.rq++; }, voiceAvailable: () => false, weather: () => '', speakerLog: () => '', checkUpdate(){}, micTest(){}, micLoop(){}};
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
    check(dots() == 3 and lyr() == 'none', "idle: lyrics page hidden, 3 dots")
    state()
    check(dots() == 4 and lyr() != 'none', "playing: lyrics page present, 4 dots")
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
    check(lyr() != 'none', "just paused: lyrics page still there")
    advance(30000); check(lyr() != 'none' and dots() == 4, "30 s after the pause: lyrics page still there (1 minute grace)")
    advance(31000); check(lyr() == 'none' and dots() == 3, "61 s after the pause: lyrics page gone, 3 dots")
    state(progress=192, playing=True)
    check(lyr() != 'none' and dots() == 4, "playing again: lyrics page back")
    state(id='b', progress=1, duration=180)
    check(cls('qbtn') == '' and cls('upnext') == '', "new song: old queue forgotten, button and box off")
    pg.evaluate("q => window.__queue('b', q)", Q); pg.wait_for_timeout(50)
    pg.click('#qbtn'); pg.wait_for_timeout(100)
    check(cls('qsheet') == 'open' and pg.evaluate("window.__calls.rq") == 1, "queue button opens the sheet and asks for a fresh queue")
    check(pg.evaluate("document.querySelectorAll('#qlist .qr').length") == 2, "sheet lists the 2 queued songs")
    pg.mouse.click(10, 10); pg.wait_for_timeout(100)
    check(cls('qsheet') == '', "tapping outside closes the sheet")
    pg.close()

    # swiping: with the lyrics page hidden, left from Now playing lands on Weather (slot 2), right comes back
    def swipe(pg, dx):
        x0 = 600 if dx < 0 else 200
        # y = 100 is the title area; the progress bar, volume and buttons are no-swipe zones on purpose
        pg.mouse.move(x0, 100); pg.mouse.down(); pg.mouse.move(x0 + dx, 105, steps=6); pg.mouse.up(); pg.wait_for_timeout(500)
    tr = lambda pg: pg.evaluate("document.getElementById('track').style.transform")
    pg = load("&page=now"); pg.evaluate("window.__state({idle:true})"); pg.wait_for_timeout(100)
    check(tr(pg) == 'translateX(-800px)', "idle, on Now playing: slot 1 (got %s)" % tr(pg))
    swipe(pg, -350)
    check(tr(pg) == 'translateX(-1600px)', "swipe left skips the hidden lyrics page and lands on Weather (got %s)" % tr(pg))
    swipe(pg, 350)
    check(tr(pg) == 'translateX(-800px)', "swipe right comes back to Now playing (got %s)" % tr(pg))
    pg.close()

    # while playing, left from Now playing reaches the lyrics page; when the music stops it moves back to Now playing
    pg = load("&page=now"); state = helpers(pg); state()
    check(tr(pg) == 'translateX(-800px)', "playing, on Now playing: slot 1 (got %s)" % tr(pg))
    swipe(pg, -350)
    check(tr(pg) == 'translateX(-1600px)', "swipe left reaches the lyrics page (got %s)" % tr(pg))
    pg.evaluate("window.__state({idle:true})"); pg.wait_for_timeout(700)
    check(tr(pg) == 'translateX(-800px)', "music stops while on lyrics: moved to Now playing (got %s)" % tr(pg))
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
    b.close()

check(not errs, "no page errors %s" % errs[:3])
print("RESULT:", "FAILED" if fails else "all checks passed")
sys.exit(1 if fails else 0)
