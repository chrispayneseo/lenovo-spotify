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
        pg.goto("file://" + UI + "/index.html?theme=day" + query)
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
    b.close()

check(not errs, "no page errors %s" % errs[:3])
print("RESULT:", "FAILED" if fails else "all checks passed")
sys.exit(1 if fails else 0)
