#!/usr/bin/env python3
"""Renders every screen of the clock UI at 800x480 with headless Chromium, optionally under a design theme.

The page is the REAL apps/clock-ui/index.html with its built-in preview data (the same ?page=...&theme=... switches preview.py uses), so a
mockup is exactly what the clock's WebView could draw. A theme is a CSS file (plus an optional JS file) from design/themes/ that is layered
over the page: nothing in index.html changes.

    python3 apps/clock-ui/design/fetch_fonts.sh                       (once; fonts are git-ignored)
    python3 apps/clock-ui/design/capture.py --theme none              (the current look, with Roboto)
    python3 apps/clock-ui/design/capture.py --theme a --scale 1.5     (writes design/out/a-<scene>.jpg)
    python3 apps/clock-ui/design/capture.py --theme b --only clock-flip-day,now-day
"""
import argparse, glob, json, os, sys
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "file://" + os.path.join(HERE, "..", "index.html")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]

D, N = "theme=day&time=10:42:36", "theme=night&time=23:07:12"
OPEN_VOICE = """(() => { var v = document.getElementById('voice'); v.className = 'open listen'; document.getElementById('vstate').textContent = 'listening';
  document.getElementById('vtext').textContent = 'Add oat milk to the shopping list'; document.getElementById('vhint').textContent = 'tap anywhere to cancel'; })()"""
OPEN_VOICE_CONFIRM = """(() => { var v = document.getElementById('voice'); v.className = 'open confirm'; document.getElementById('vstate').textContent = 'sending in 4 s';
  document.getElementById('vtext').textContent = 'Add oat milk to the shopping list'; document.getElementById('vhint').textContent = 'tap anywhere to cancel'; })()"""
OPEN_LOG = """(() => { var l = document.getElementById('logview'); l.className = 'open';
  l.textContent = 'newest first - tap close at top right\\nUPDATER idle (v44, updated-system-app, install-permission granted)\\nWEATHER ok Home\\nDECK personal: connected, state docked\\nPODCASTS ok\\nMIC: input ok, 1 channel, 48 kHz\\nspeaker: librespot running, device Smart Clock\\nwifi online [COMPLETED] try1 ok\\n';
  ['logclose', 'logupd', 'logmic', 'logloop'].forEach(i => document.getElementById(i).className = 'open'); })()"""
OPEN_SSH = """(() => { document.querySelector('#dksheetbox h3').textContent = 'Open Terminal on';
  document.getElementById('dkslist').innerHTML = '<div class="dev"><div class="nm">alfred</div></div><div class="dev"><div class="nm">pi</div></div><div class="dev"><div class="nm">nas</div></div>';
  document.getElementById('dksheet').className = 'open'; })()"""
TOAST = """(() => { var t = document.getElementById('wtoast'); t.textContent = 'Personal: not available'; t.style.display = 'block'; })()"""

# (id, group, query, js to run before the shot)
SCENES = [
    ("clock-flip-day",     "faces",  "page=clock&%s&frozen=1" % D, ""),
    ("clock-flip-night",   "faces",  "page=clock&%s&frozen=1" % N, ""),
    ("clock-flip-amber",   "faces",  "page=clock&%s&frozen=1&tint=amber" % N, ""),
    ("clock-light-day",    "faces",  "page=clock&%s&frozen=1&face=light&rain=soon" % D, ""),
    ("clock-light-night",  "faces",  "page=clock&%s&frozen=1&face=light&tint=amber&rain=now&code=63" % N, ""),
    ("clock-ring-day",     "faces",  "page=clock&%s&frozen=1&face=ring" % D, ""),
    ("clock-ring-night",   "faces",  "page=clock&%s&frozen=1&face=ring" % N, ""),
    ("clock-focus-chip",   "faces",  "page=clock&%s&frozen=1&focus=run&fleft=848&ftotal=20" % D, ""),
    ("now-day",            "player", "page=now&%s&frozen=1&t=71&art=1" % D, ""),
    ("now-night",          "player", "page=now&%s&frozen=1&t=71&art=3" % N, ""),
    ("now-warm",           "player", "page=now&%s&frozen=1&t=71&art=2" % D, ""),
    ("now-upnext",         "player", "page=now&%s&frozen=1&t=235&art=2" % D, ""),
    ("lyrics-day",         "player", "page=lyrics&%s&frozen=1&t=72&art=1" % D, ""),
    ("lyrics-night",       "player", "page=lyrics&%s&frozen=1&t=72&art=3" % N, ""),
    ("sheet-devices",      "player", "page=now&%s&frozen=1&t=71&art=2&sheet=1" % D, ""),
    ("sheet-queue",        "player", "page=now&%s&frozen=1&t=71&art=2&sheet=queue" % D, ""),
    ("podcast-clock",      "player", "page=now&%s&frozen=1&t=71&podplay=1" % D, ""),
    ("podcast-remote",     "player", "page=now&%s&frozen=1&t=71&remote=1" % N, ""),
    ("focus-idle",         "tools",  "page=focus&%s&frozen=1" % D, ""),
    ("focus-run",          "tools",  "page=focus&%s&frozen=1&focus=run&fleft=848&ftotal=20" % D, ""),
    ("focus-paused",       "tools",  "page=focus&%s&frozen=1&focus=pause&fleft=1250&ftotal=30" % N, ""),
    ("focus-done",         "tools",  "page=focus&%s&frozen=1&focus=done&ftotal=20" % D, ""),
    ("weather-day",        "tools",  "page=weather&%s&frozen=1" % D, ""),
    ("weather-night",      "tools",  "page=weather&%s&frozen=1" % N, ""),
    ("weather-rain",       "tools",  "page=weather&%s&frozen=1&code=63" % D, ""),
    ("deck-day",           "tools",  "page=deck&%s&frozen=1&dock=personal" % D, ""),
    ("deck-night",         "tools",  "page=deck&%s&frozen=1&dock=personal&muted=1" % N, ""),
    ("deck-none",          "tools",  "page=deck&%s&frozen=1&dock=none" % N, ""),
    ("deck-two",           "tools",  "page=deck&%s&frozen=1&dock=both" % D, ""),
    ("deck-picker",        "tools",  "page=deck&%s&frozen=1&dock=personal" % D, OPEN_SSH),
    ("panel-day",          "tools",  "page=clock&%s&frozen=1&panel=1" % D, ""),
    ("panel-night",        "tools",  "page=clock&%s&frozen=1&panel=1&tint=amber" % N, ""),
    ("voice-listen",       "system", "page=clock&%s&frozen=1" % N, OPEN_VOICE),
    ("voice-confirm",      "system", "page=clock&%s&frozen=1" % D, OPEN_VOICE_CONFIRM),
    ("log-view",           "system", "page=clock&%s&frozen=1" % N, OPEN_LOG),
    ("toast",              "system", "page=deck&%s&frozen=1&dock=personal" % D, TOAST),
]


def fonts_css():
    out = []
    for f in sorted(glob.glob(os.path.join(HERE, "fonts", "*.woff2"))):
        fam, w = os.path.basename(f)[:-6].rsplit("-", 1)
        name = " ".join(x.title() for x in fam.split("-"))
        out.append('@font-face{font-family:"%s";font-weight:%s;font-style:normal;src:url("file://%s") format("woff2")}' % (name, w, f))
    return "\n".join(out)


MOVEMENTS = ("brutal", "nouveau", "deco", "bauhaus", "memphis")


def theme_files(name):
    css = fonts_css()
    js = ""
    if name != "none":
        parts = ("base", "flat", name) if name in MOVEMENTS else ("base", name)
        for part in parts:
            p = os.path.join(HERE, "themes", part + ".css")
            if os.path.exists(p):
                css += "\n" + open(p).read()
        for part in ("base", name):
            jp = os.path.join(HERE, "themes", part + ".js")
            if os.path.exists(jp):
                js += "\n" + open(jp).read()
    return css, js


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--theme", default="none")
    ap.add_argument("--scale", type=float, default=1.5)
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--only", default="")
    ap.add_argument("--quality", type=int, default=88)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    css, js = theme_files(a.theme)
    only = set(x for x in a.only.split(",") if x)
    inject = "document.addEventListener('DOMContentLoaded', function () { var s = document.createElement('style'); s.id = 'design-theme'; s.textContent = %s; document.head.appendChild(s); });" % json.dumps(css)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
        ctx = b.new_context(viewport={"width": 800, "height": 480}, device_scale_factor=a.scale)
        for sid, group, q, run in SCENES:
            if only and sid not in only:
                continue
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.add_init_script(inject)
            pg.goto(URL + "?" + q)
            pg.evaluate("document.fonts.ready.then(() => 1)")
            pg.wait_for_timeout(1200)
            if js:
                pg.evaluate(js); pg.wait_for_timeout(150)
            if run:
                pg.evaluate(run)
            pg.wait_for_timeout(500)
            path = os.path.join(a.out, "%s-%s.jpg" % (a.theme, sid))
            pg.screenshot(path=path, type="jpeg", quality=a.quality)
            print("wrote", os.path.basename(path), ("  ERRORS: %s" % errs) if errs else "")
            pg.close()


if __name__ == "__main__":
    main()
