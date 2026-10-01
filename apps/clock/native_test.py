#!/usr/bin/env python3
"""Exercise the page's native-mode hooks (window.__state/__art/__lyrics/__devices) with a fake `Android` bridge in headless
Chromium; writes apps/clock/build/native-*.png and prints the calls the page made to the bridge."""
import glob, os, sys, json
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "file://" + os.path.join(HERE, "..", "clock-ui", "index.html")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
STUB = """window.__calls=[];window.Android={isNative:function(){return true},tz:function(){return 'Europe/London'},
setNight:function(n){__calls.push('setNight '+n)},cmd:function(c){__calls.push('cmd '+c)},volume:function(v){__calls.push('volume '+v)},
transfer:function(i){__calls.push('transfer '+i)},beat:function(){__calls.push('beat')},speakerTest:function(){__calls.push('speakerTest')},checkUpdate:function(){__calls.push('checkUpdate')},micTest:function(){__calls.push('micTest')},voiceAvailable:function(){return true},voiceStart:function(){__calls.push('voiceStart')},voiceCancel:function(){__calls.push('voiceCancel')},micLoop:function(){__calls.push('micLoop')},speakerLog:function(){return 'running / ok\\n[INFO] line one\\n[WARN] line two'},seek:function(m){__calls.push('seek '+m)},refreshDevices:function(){__calls.push('refreshDevices')}};"""
cv = """(function(){var c=document.createElement('canvas');c.width=c.height=300;var g=c.getContext('2d');var r=g.createLinearGradient(0,0,300,300);
r.addColorStop(0,'#9be15d');r.addColorStop(1,'#00799e');g.fillStyle=r;g.fillRect(0,0,300,300);return c.toDataURL('image/jpeg')})()"""
out = os.path.join(HERE, "build"); os.makedirs(out, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    pg = b.new_page(viewport={"width": 800, "height": 480}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script(STUB)
    pg.goto(URL + "?page=clock&frozen=1"); pg.wait_for_timeout(300)
    pg.screenshot(path=os.path.join(out, "native-idle-clock.png"))
    pg.evaluate("showPageHack=0") if False else None
    # idle state on the now page
    pg.goto(URL + "?page=now&frozen=1&theme=night"); pg.wait_for_timeout(300)
    pg.evaluate("window.__state({idle:true})"); pg.wait_for_timeout(1200)
    pg.screenshot(path=os.path.join(out, "native-idle-now.png"))
    st = {"id": "t1", "title": "Teal Song With A Really Long Name That Wraps", "artist": "Some Artist, Other Artist", "album": "The Album",
          "duration": 200.0, "progress": 61.5, "playing": True, "device": "Kitchen", "deviceId": "d1", "supportsVolume": True, "volume": 40}
    pg.evaluate("window.__state(%s)" % json.dumps(st))
    pg.evaluate("window.__art('t1', %s)" % cv)
    pg.evaluate("window.__lyrics('t1', [[0,'first line'],[30,'second line'],[60,'third line is current'],[90,'fourth']])")
    pg.evaluate("window.__lyrics('stale', [[0,'WRONG']])")      # must be ignored
    pg.wait_for_timeout(1400)
    pg.screenshot(path=os.path.join(out, "native-playing.png"))
    pg.evaluate("document.getElementById('bplay').click();document.getElementById('bnext').click();document.getElementById('bprev').click();document.getElementById('devbtn').click()")
    pg.evaluate("window.__devices([{id:'d1',n:'Kitchen',t:'Speaker',v:true,sel:true},{id:'d2',n:'Phone <b>',t:'Smartphone',v:false}])")
    pg.wait_for_timeout(300)
    pg.screenshot(path=os.path.join(out, "native-sheet.png"))
    pg.evaluate("document.querySelectorAll('.dev')[1].click()")
    print("page now:", pg.evaluate("document.getElementById('lyhead').textContent"), "| lyric nodes:", pg.evaluate("document.querySelectorAll('.ln').length"))
    print("clock text:", pg.evaluate("document.getElementById('date').textContent"))
    print("bridge calls:", pg.evaluate("window.__calls"))
    pg.wait_for_timeout(500)
    # seek: tap 75% along the progress bar
    r = pg.evaluate("(function(){var r=document.querySelector('#prog .bar').getBoundingClientRect();return [r.left,r.width,r.top]})()")
    pg.mouse.move(r[0] + r[1] * 0.75, r[2] + 3); pg.mouse.down(); pg.mouse.up()
    print("seek calls:", [c for c in pg.evaluate("window.__calls") if c.startswith("seek")])
    # status line hidden normally, shown on a problem, toggled by long-press on the dots
    pg.evaluate("window.__status('wifi offline test', false)")
    print("status shown when ok:", pg.evaluate("getComputedStyle(document.getElementById('status')).display"))
    pg.evaluate("window.__status('wifi offline test', true)")
    print("status shown on problem:", pg.evaluate("getComputedStyle(document.getElementById('status')).display"))
    pg.evaluate("window.__status('x', false)")
    pg.mouse.move(400, 462); pg.mouse.down(); pg.wait_for_timeout(1200); pg.mouse.up()
    print("status after long-press:", pg.evaluate("getComputedStyle(document.getElementById('status')).display"))
    # plain lyrics
    pg.evaluate("window.__lyrics('t1', [[-1,'plain one'],[-1,'plain two']])")
    print("plain mode:", pg.evaluate("document.getElementById('lylines').className"), "|", pg.evaluate("document.getElementById('lyhead').textContent"))
    pg.wait_for_timeout(5200); print("beats:", len([c for c in pg.evaluate("window.__calls") if c == "beat"]))
    pg.goto(URL + "?page=clock&frozen=1"); pg.wait_for_timeout(300)
    b0 = pg.evaluate("(function(){var r=document.getElementById('date').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()")
    pg.mouse.move(b0[0], b0[1]); pg.mouse.down(); pg.wait_for_timeout(1700); pg.mouse.up()
    print("speaker test triggered by long-press on date:", "speakerTest" in pg.evaluate("window.__calls"))
    pg.goto(URL + "?page=clock&frozen=1"); pg.wait_for_timeout(300)
    pg.evaluate("window.__status('wifi ok | speaker restarting', true)")
    pg.click("#status"); pg.wait_for_timeout(300)
    print("log view text:", repr(pg.evaluate("document.getElementById('logview').textContent")), "open:", pg.evaluate("document.getElementById('logview').className"))
    pg.screenshot(path=os.path.join(out, "native-logview.png"))
    pg.click("#logupd"); pg.wait_for_timeout(200)
    print("check update triggered:", "checkUpdate" in pg.evaluate("window.__calls"))
    pg.click("#logmic"); pg.wait_for_timeout(200)
    print("mic test triggered:", "micTest" in pg.evaluate("window.__calls"))
    pg.click("#logloop"); pg.wait_for_timeout(200)
    print("record+play triggered:", "micLoop" in pg.evaluate("window.__calls"))
    pg.click("#logclose"); pg.wait_for_timeout(200)
    print("log view after close:", repr(pg.evaluate("document.getElementById('logview').className")))
    pg.goto(URL + "?page=now&frozen=1&theme=night"); pg.wait_for_timeout(400)
    print("mic button visible:", pg.evaluate("getComputedStyle(document.getElementById('micbtn')).display"))
    pg.click("#micbtn"); pg.wait_for_timeout(200)
    print("voiceStart called:", "voiceStart" in pg.evaluate("window.__calls"), "| overlay:", pg.evaluate("document.getElementById('voice').className"))
    pg.evaluate("window.__voice('listening', 'remind me to call the')"); pg.wait_for_timeout(200)
    pg.screenshot(path=os.path.join(out, "native-voice-listening.png"))
    pg.evaluate("window.__voice('done', 'remind me to call the dentist tomorrow at three')"); pg.wait_for_timeout(200)
    pg.screenshot(path=os.path.join(out, "native-voice-done.png"))
    pg.click("#voice"); pg.wait_for_timeout(200)
    print("cancel -> voiceCancel called:", "voiceCancel" in pg.evaluate("window.__calls"), "| overlay closed:", pg.evaluate("document.getElementById('voice').className") == "")
    print("page errors:", errs)
    b.close()
