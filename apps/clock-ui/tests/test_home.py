#!/usr/bin/env python3
"""Headless-browser checks of the Media page (12) and Status page (13) and the clock-face alert dot.
    python3 apps/clock-ui/tests/test_home.py
Sample data is made up; no real titles, addresses or names."""
import glob, json, os, sys
from playwright.sync_api import sync_playwright
UI = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(UI, "preview")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
fails = []
def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok: fails.append(msg)

T0 = 1790000000000
INIT = "window.__t = %d; Date.now = () => window.__t;" % T0
BASE = "frozen=1&fbnone=1&playing=0&play=off&theme=day&time=10:00:00&"
MEDIA = {"t": 1, "looking": [{"title": "Severance S03", "note": "searching"}, {"title": "The Bear S04", "note": "missing 3 eps"}, {"title": "Oppenheimer", "note": "not found yet"}],
         "downloading": {"items": [{"title": "Severance S02E04", "pct": 71, "speed": 4400000}, {"title": "Dune: Part Two", "pct": 22, "speed": 9000000}], "more": 1, "speed": 13400000},
         "plex": [{"title": "Shogun S01E10", "when": "today"}, {"title": "Dune: Part Two", "when": "yesterday"}], "errors": {}, "ages": {}}
def light(i, label, state, note=""): return {"id": i, "label": label, "state": state, "note": note}
LIGHTS_OK = [light("internet", "Internet", "ok", "Online"), light("dell", "Dell", "ok", "Healthy"), light("clock", "Clock", "ok", "Healthy"), light("ha", "Home Assistant", "ok", "Connected"),
             light("plex", "Plex", "ok", "Running"), light("qbit", "qBittorrent", "ok", "Running"), light("arr", "Sonarr/Radarr", "ok", "Running")]
STATUS = {"t": 1, "lights": LIGHTS_OK, "overall": "ok", "home": {"home": 2, "total": 3, "people": [{"name": "Alex", "home": True}, {"name": "Sam", "home": False}, {"name": "Jo", "home": True}]},
          "broadband": {"up": True, "pingMs": 12.5, "downMbps": 480.0, "lastOutage": "2026-12-01T03:12:00+00:00"}, "dell": {"diskPct": 40, "memPct": 50, "tempC": 51.0, "failed": []},
          "clock": {"storagePct": 10, "wifiDbm": -52, "version": "2.5.0-home", "lastUpdateCheck": T0 - 120000, "uptimeS": 9000, "age": 30}}
def status(**kw):
    s = json.loads(json.dumps(STATUS)); s.update(kw); return s

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    errs = []
    def load(q):
        pg = b.new_page(viewport={"width": 800, "height": 480}); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script(INIT)
        pg.goto("file://" + UI + "/index.html?" + (BASE.replace("theme=day&", "") if "theme=" in q else BASE) + q); pg.wait_for_timeout(400); return pg      # a theme in q replaces the default day theme
    dots = lambda pg: pg.evaluate("document.getElementById('dots').children.length")
    shown = lambda pg, sel: pg.evaluate("s => getComputedStyle(document.querySelector(s)).display !== 'none'", sel)
    push = lambda pg, fn, o: pg.evaluate("([f, o]) => window[f](o)", [fn, o])
    text = lambda pg, sel: pg.evaluate("s => document.querySelector(s).innerText", sel)
    order = lambda pg: pg.evaluate("Array.from(document.querySelectorAll('#track > .page')).filter(e => getComputedStyle(e).display !== 'none').map(e => e.id)")

    # 1-3: the pages exist only when the Dell says so
    pg = load("page=clock"); n0 = dots(pg)
    check(not shown(pg, "#pmd") and not shown(pg, "#pst"), "pages hidden until the Dell says they exist")
    push(pg, "__homeMedia", {"exists": True, "media": True, "status": True}); push(pg, "__homeStatus", {"exists": True, "media": True, "status": True}); pg.wait_for_timeout(100)
    o = order(pg)
    check(dots(pg) == n0 + 2 and shown(pg, "#pmd") and shown(pg, "#pst"), "exists -> two more dots (%d -> %d)" % (n0, dots(pg)))
    check("p7" in o and o[o.index("p7") + 1:o.index("p7") + 3] == ["pmd", "pst"], "order: Agenda, then Media, then Status (%s)" % o)
    push(pg, "__homeMedia", {"off": True}); pg.wait_for_timeout(50)
    check(not shown(pg, "#pmd") and shown(pg, "#pst") and dots(pg) == n0 + 1, "off for media removes only Media")
    push(pg, "__homeStatus", {"off": True}); pg.wait_for_timeout(50)
    check(dots(pg) == n0 and not shown(pg, "#pst"), "off for both: dots back to %d" % n0)
    push(pg, "__homeMedia", {"exists": True, "media": False, "status": True}); pg.wait_for_timeout(50)
    check(not shown(pg, "#pmd"), "exists with media:false keeps Media hidden"); pg.close()

    # 4: titles in each column
    pg = load("page=media&media=1")
    check(shown(pg, "#pmd"), "?page=media&media=1 opens the Media page")
    pg.screenshot(path=OUT + "/home-media-day.png")            # the page's own made-up sample data
    push(pg, "__homeMedia", MEDIA); pg.wait_for_timeout(100)
    t = text(pg, "#pmd")
    check(all(x in t for x in ("Severance S03", "searching", "The Bear S04", "missing 3 eps", "Severance S02E04", "71%", "Dune: Part Two", "Shogun S01E10", "today")), "titles, notes, percent and dates shown")
    check(all(x.lower() in t.lower() for x in ("looking for", "downloading", "new in plex")), "three column headers")
    check("+ 1 more queued" in t and "13.4 mb/s" in t.lower(), "'more queued' and the total speed shown"); pg.close()

    # 5-6: escaping and long titles
    pg = load("page=media&media=1")
    evil = 'Dune: Part <Two> & "Friends" <img src=x onerror=window.__pwn=1> ' + "x" * 120
    m2 = json.loads(json.dumps(MEDIA)); m2["looking"][0]["title"] = evil; m2["plex"][0]["title"] = evil; m2["downloading"]["items"][0]["title"] = evil
    push(pg, "__homeMedia", m2); pg.wait_for_timeout(150)
    check(pg.evaluate("document.querySelectorAll('#pmd img, #pmd two').length") == 0 and pg.evaluate("window.__pwn") is None, "markup in a title is shown as text, not built")
    check("<Two>" in text(pg, "#pmd"), "the literal <Two> is visible")
    ov = pg.evaluate("""() => { const r = document.getElementById('pmd').getBoundingClientRect(); let bad = [];
        document.querySelectorAll('#pmd .mdn, #pmd .mds').forEach(e => { const b = e.getBoundingClientRect(); if (b.right > r.right + 1 || b.left < r.left - 1) bad.push(e.className); });
        const cs = getComputedStyle(document.querySelector('#pmd .mdn')); return {bad: bad, sw: document.getElementById('pmd').scrollWidth, ell: cs.textOverflow, ws: cs.whiteSpace}; }""")
    check(ov["bad"] == [] and ov["sw"] <= 800 and ov["ell"] == "ellipsis" and ov["ws"] == "nowrap", "120+ character titles are clipped to one line, nothing overflows 800 px (%s)" % ov)
    pg.close()

    # scrolling: every item is there, each column scrolls on its own, and a refresh does not throw you back to the top
    pg = load("page=media&media=1")
    big = json.loads(json.dumps(MEDIA)); big["looking"] = [{"title": "Show %d S01" % i, "note": "missing 1 ep"} for i in range(30)]
    big["downloading"]["items"] = [{"title": "Item %d" % i, "pct": i, "speed": 1000} for i in range(20)]; big["downloading"]["more"] = 3
    big["plex"] = [{"title": "Film %d" % i, "when": "today"} for i in range(15)]
    push(pg, "__homeMedia", big); pg.wait_for_timeout(150)
    info = pg.evaluate("""() => Array.from(document.querySelectorAll('#pmd .mdl')).map(e => ({rows: e.querySelectorAll('.mdr').length, scrolls: e.scrollHeight > e.clientHeight + 5, oy: getComputedStyle(e).overflowY, ta: getComputedStyle(e.querySelector('.mdr')).touchAction}))""")
    check([i["rows"] for i in info] == [30, 20, 15] and all(i["scrolls"] for i in info), "every item is in its column (30, 20, 15) and each column scrolls (%s)" % info)
    check(all(i["oy"] in ("auto", "scroll") and "pan-y" in i["ta"] for i in info), "columns scroll with a finger (overflow auto, touch-action pan-y)")
    check("30" in text(pg, "#pmd #mdc0 .mdh") and "23" in text(pg, "#pmd #mdc1 .mdh") and "15" in text(pg, "#pmd #mdc2 .mdh"), "each column header shows how many there are (30, 23 = 20 + 3 queued, 15)")
    pg.mouse.move(140, 250); pg.mouse.wheel(0, 300); pg.wait_for_timeout(300)
    st0 = pg.evaluate("document.querySelector('#mdc0 .mdl').scrollTop")
    check(st0 > 100, "wheel/finger over the first column scrolls it (scrollTop %s)" % st0)
    check(pg.evaluate("document.querySelector('#mdc1 .mdl').scrollTop") == 0, "the other columns stay where they were")
    push(pg, "__homeMedia", big); pg.evaluate("window.__mdEnter(true)"); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelector('#mdc0 .mdl').scrollTop") == st0, "a refresh with the same list keeps your scroll position")
    big2 = json.loads(json.dumps(big)); big2["looking"].append({"title": "New one", "note": "searching"})
    push(pg, "__homeMedia", big2); pg.wait_for_timeout(200)
    check(abs(pg.evaluate("document.querySelector('#mdc0 .mdl').scrollTop") - st0) <= 2, "and so does a refresh that adds an item at the end")
    pg.close()

    # the strip above the panels: summary on the left, the time on the right
    pg = load("page=media&media=1")
    push(pg, "__homeMedia", MEDIA); pg.wait_for_timeout(150)
    sm = text(pg, "#mdsum").lower()
    check("3 looking" in sm and "3 downloading" in sm and "13.4 mb/s" in sm, "Media strip: counts and the download speed (%r)" % sm)
    check(text(pg, "#mdclk") == "10:00", "Media strip: the time on the right (%r)" % text(pg, "#mdclk"))
    pg.evaluate("window.__tick('10:05:30')"); pg.evaluate("window.__mdEnter(true)")
    check(text(pg, "#mdclk") == "10:05", "the time follows the clock (%r)" % text(pg, "#mdclk"))
    g = pg.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect(); const a = r('#mdsum'), t = r('#mdclk'), p = r('#mdc0');
        return {sumRight: a.right, clkLeft: t.left, clkRight: t.right, top: Math.max(a.bottom, t.bottom), panelTop: p.top}; }""")
    check(g["sumRight"] <= g["clkLeft"] + 1 and g["top"] <= g["panelTop"] and g["clkRight"] <= 800, "the strip sits above the panels and the summary never runs into the time (%s)" % g)
    long = json.loads(json.dumps(MEDIA)); long["looking"] = [{"title": "x%d" % i, "note": "n"} for i in range(40)]; long["downloading"]["items"] = [{"title": "d%d" % i, "pct": 1, "speed": 1} for i in range(30)]; long["downloading"]["more"] = 120
    push(pg, "__homeMedia", long); pg.wait_for_timeout(100)
    g = pg.evaluate("() => { const a = document.querySelector('#mdsum').getBoundingClientRect(), t = document.querySelector('#mdclk').getBoundingClientRect(); return a.right <= t.left + 1; }")
    check(g, "even with big numbers the summary stays clear of the time")
    pg.screenshot(path=OUT + "/home-media-strip.png"); pg.close()
    pg = load("page=status&status=ok")
    check("all systems ok" in text(pg, "#stsum").lower() and pg.evaluate("document.querySelector('#stsumb').className.indexOf('ok') >= 0") and text(pg, "#stclk") == "10:00", "Status strip: all fine -> 'All systems OK' with a green dot, and the time")
    push(pg, "__homeStatus", status(overall="warn", lights=[light("internet", "Internet", "ok", "Online"), light("dell", "Dell", "warn", "Disk 85% full")] + LIGHTS_OK[2:])); pg.wait_for_timeout(100)
    check("dell" in text(pg, "#stsum").lower() and "disk 85% full" in text(pg, "#stsum").lower() and "warn" in pg.evaluate("document.querySelector('#stsumb').className"), "one warning: the strip names it")
    two = status(overall="bad", lights=[light("internet", "Internet", "bad", "Down"), light("dell", "Dell", "warn", "Disk 85% full")] + LIGHTS_OK[2:])
    push(pg, "__homeStatus", two); pg.wait_for_timeout(100)
    t = text(pg, "#stsum").lower()
    check(t.startswith("internet") and "+1 more" in t and "bad" in pg.evaluate("document.querySelector('#stsumb').className"), "two problems: the worse one first, '+1 more' (%r)" % t)
    never = status(overall="warn", lights=LIGHTS_OK[:2] + [light("clock", "Clock", "unknown", "Not reporting yet")] + LIGHTS_OK[3:])
    push(pg, "__homeStatus", never); pg.wait_for_timeout(100)
    check("clock" in text(pg, "#stsum").lower(), "a clock that never reported counts as a warning")
    push(pg, "__homeStatus", {"down": True}); pg.evaluate("window.__stEnter(true)"); pg.wait_for_timeout(100)
    check("not reachable" in text(pg, "#stsum").lower() and "bad" in pg.evaluate("document.querySelector('#stsumb').className"), "the Dell unreachable: the strip says so, in red")
    pg.close()
    pg = load("page=status&status=ok")
    longn = status(overall="warn", lights=[light("dell", "Dell", "warn", "x" * 150)] + LIGHTS_OK[2:])
    push(pg, "__homeStatus", longn); pg.wait_for_timeout(100)
    g = pg.evaluate("() => { const a = document.querySelector('#stsum').getBoundingClientRect(), t = document.querySelector('#stclk').getBoundingClientRect(), l = document.querySelector('#stl').getBoundingClientRect(); return {ok: a.right <= t.left + 1, above: Math.max(a.bottom, t.bottom) <= l.top}; }")
    check(g["ok"] and g["above"], "a very long problem text is clipped, not pushed into the time or the lights (%s)" % g)
    pg.screenshot(path=OUT + "/home-status-strip.png"); pg.close()

    # 7: empty lists
    pg = load("page=media&media=1")
    push(pg, "__homeMedia", {"t": 1, "looking": [], "downloading": {"items": [], "more": 0, "speed": 0}, "plex": [], "errors": {}, "ages": {}}); pg.wait_for_timeout(100)
    t = text(pg, "#pmd")
    check("Nothing missing" in t and "Nothing downloading" in t and "Nothing new" in t, "empty lists say so plainly"); pg.close()

    # 8: one source down
    pg = load("page=media&media=1")
    m3 = json.loads(json.dumps(MEDIA)); m3["looking"] = None; m3["errors"] = {"sonarr": "not reachable"}
    push(pg, "__homeMedia", m3); pg.wait_for_timeout(100)
    cols = pg.evaluate("Array.from(document.querySelectorAll('#pmd .mdc')).map(e => e.innerText)")
    check(len(cols) == 3 and "Sonarr not reachable" in cols[0] and "Sonarr" not in cols[1] + cols[2] and "Dune: Part Two" in cols[1] and "Shogun" in cols[2], "only Looking for says Sonarr is down; the others still show")
    m4 = json.loads(json.dumps(MEDIA)); m4["errors"] = {"plex": "rejected"}; m4["ages"] = {"plex": 420}
    push(pg, "__homeMedia", m4); pg.wait_for_timeout(100)
    cols = pg.evaluate("Array.from(document.querySelectorAll('#pmd .mdc')).map(e => e.innerText)")
    check("Plex login rejected" in cols[2] and "Shogun S01E10" in cols[2] and "7 min" in cols[2], "a stale list stays on screen with 'login rejected' and its age")
    pg.close()

    # 10-11: Dell down, stale footer
    pg = load("page=media&media=1")
    pg.evaluate("window.__homeMedia({off: true})"); pg.evaluate("window.__homeMedia({exists: true, media: true, status: true})"); pg.evaluate("window.__homeMedia({down: true})")
    pg.evaluate("window.__mdEnter(true)"); pg.wait_for_timeout(100)
    check("not reachable" in text(pg, "#pmd").lower(), "no data and the Dell down: says the Dell is not reachable"); pg.close()
    pg = load("page=media&media=1"); pg.evaluate("window.__mdEnter(true)")
    f0 = text(pg, "#mdfoot")
    pg.evaluate("window.__t += 6*60000; window.__mdEnter(true)"); f6 = text(pg, "#mdfoot"); c6 = pg.evaluate("document.getElementById('mdfoot').className")
    pg.evaluate("window.__t += 10*60000; window.__mdEnter(true)"); f16 = text(pg, "#mdfoot")
    check("Updated" in f0 and "6 min" in f6 and "late" in c6 and "Out of date" in f16 and "16 min" in f16, "footer: fresh (%s), 6 min amber (%s), 16 min out of date (%s)" % (f0, f6, f16))
    pg.close()

    # status page
    pg = load("page=status&status=ok")
    check(shown(pg, "#pst"), "?page=status&status=ok opens the Status page")
    lights = pg.evaluate("Array.from(document.querySelectorAll('#pst .stl')).map(e => [e.className, e.innerText])")
    check(len(lights) == 7 and all("ok" in c for c, _ in lights) and "Internet" in lights[0][1] and "Sonarr/Radarr" in lights[6][1], "seven green lights in order")
    t = text(pg, "#pst")
    check("2 of 3" in t and "12" in t and "480" in t and "40%" in t and "-52" in t.replace("−", "-"), "who's home, broadband, Dell and clock numbers shown")
    pg.screenshot(path=OUT + "/home-status-ok-day.png")
    pg.evaluate("document.getElementById('sthome').click()") ; pg.wait_for_timeout(100)
    tt = text(pg, "#pst")
    check("Alex" in tt and "Sam" in tt, "tapping the home card shows names"); pg.close()
    pg = load("page=status&status=ok")
    push(pg, "__homeStatus", status(overall="warn", lights=[light("internet", "Internet", "ok", "Online"), light("dell", "Dell", "warn", "Disk 85% full")] + LIGHTS_OK[2:])); pg.wait_for_timeout(100)
    check(pg.evaluate("document.querySelectorAll('#pst .stl.warn').length") == 1 and "Disk 85% full" in text(pg, "#pst"), "a warn light shows its note")
    pg.close()
    pg = load("page=status&status=ok")
    ha = status(overall="bad", lights=[light("internet", "Internet", "unknown", "No data"), LIGHTS_OK[1], LIGHTS_OK[2], light("ha", "Home Assistant", "bad", "Token rejected")] + LIGHTS_OK[4:], home={"unknown": True}, broadband=None)
    push(pg, "__homeStatus", ha); pg.wait_for_timeout(100)
    t = text(pg, "#pst")
    check(pg.evaluate("document.querySelectorAll('#pst .stl.bad').length") == 1 and "Token rejected" in t and "Unknown" in t and "0 of" not in t, "HA 401: red HA light, presence Unknown, never '0 of 3'")
    pg.screenshot(path=OUT + "/home-status-bad-day.png"); pg.close()
    pg = load("page=status&status=ok")
    push(pg, "__homeStatus", {"down": True}); pg.evaluate("window.__stEnter(true)"); pg.wait_for_timeout(100)
    chips = pg.evaluate("Array.from(document.querySelectorAll('#pst .stl')).map(e => [e.className, e.innerText])")
    check(len(chips) == 1 and "bad" in chips[0][0] and "Dell" in chips[0][1] and "not reachable" in chips[0][1].lower() and pg.evaluate("document.querySelectorAll('#pst .stl.ok').length") == 0, "Dell unreachable: one red chip, no green lights from old data")
    pg.close()
    pg = load("page=status&status=ok")
    pg.evaluate("window.__t += 11*60000; window.__stEnter(true)"); pg.wait_for_timeout(100)
    check(pg.evaluate("document.querySelectorAll('#pst .stl.ok').length") == 0, "an answer older than 10 minutes never shows green"); pg.close()

    # themes
    for th, extra in (("night", ""), ("night", "&tint=amber")):
        pg = load("page=media&media=1&" + "theme=night" + extra); pg.screenshot(path=OUT + "/home-media-%s.png" % ("amber" if extra else "night"))
        pg.close(); pg = load("page=status&status=ok&" + "theme=night" + extra); pg.screenshot(path=OUT + "/home-status-%s.png" % ("amber" if extra else "night")); pg.close()
    check(errs == [], "no page errors %s" % errs[:2])
    b.close()
print("\nALL OK" if not fails else "\nFAILED: %d" % len(fails))
sys.exit(1 if fails else 0)
