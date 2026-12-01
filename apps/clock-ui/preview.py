#!/usr/bin/env python3
"""Render design previews of apps/clock-ui/index.html at the clock's 800x480 using headless Chromium.
Usage (needs `pip install playwright pillow` and a Chromium; this sandbox has one under /opt/pw-browsers):
    python3 apps/clock-ui/preview.py [outdir]
Writes PNGs, a flip-animation contact sheet and an animated GIF. Preview uses mock data only."""
import glob, os, sys
from playwright.sync_api import sync_playwright
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "preview")
os.makedirs(OUT, exist_ok=True)
URL = "file://" + os.path.join(HERE, "index.html")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]

shots = [
    ("clock-day",    "?page=clock&theme=day&time=10:42:36&frozen=1"),
    ("clock-night",  "?page=clock&theme=night&time=23:07:12&frozen=1"),
    ("now-day",      "?page=now&theme=day&time=10:42:36&frozen=1&t=71"),
    ("now-night",    "?page=now&theme=night&time=23:07:12&frozen=1&t=71"),
    ("lyrics-day",   "?page=lyrics&theme=day&time=10:42:36&frozen=1&t=72"),
    ("lyrics-night", "?page=lyrics&theme=night&time=23:07:12&frozen=1&t=72"),
    ("devices-day",  "?page=now&theme=day&time=10:42:36&frozen=1&t=71&sheet=1"),
    ("art1-now-day",   "?page=now&theme=day&time=10:42:36&frozen=1&t=71&art=1"),
    ("art2-now-day",   "?page=now&theme=day&time=10:42:36&frozen=1&t=71&art=2"),
    ("art3-now-night", "?page=now&theme=night&time=23:07:12&frozen=1&t=71&art=3"),
    ("art4-now-day",   "?page=now&theme=day&time=10:42:36&frozen=1&t=71&art=4"),
    ("art5-now-day",   "?page=now&theme=day&time=10:42:36&frozen=1&t=71&art=5"),
    ("art1-lyrics-day","?page=lyrics&theme=day&time=10:42:36&frozen=1&t=72&art=1"),
    ("art2-devices",   "?page=now&theme=day&time=10:42:36&frozen=1&t=71&art=2&sheet=1"),
    ("devices-many",  "?page=now&theme=day&time=10:42:36&frozen=1&t=71&art=2&sheet=1&devs=many"),
    ("lyrics-longline","?page=lyrics&theme=night&time=23:07:12&frozen=1&t=73&art=3"),
    ("lyrics-plain",   "?page=lyrics&theme=day&time=10:42:36&frozen=1&t=0&art=1&lyrics=plain"),
    ("novolume-night", "?page=now&theme=night&time=23:07:12&frozen=1&t=71&novol=1"),
    ("weather-clock-day",   "?page=clock&theme=day&time=10:42:36&frozen=1"),
    ("weather-clock-night", "?page=clock&theme=night&time=23:07:12&frozen=1"),
    ("weather-clock-rain",  "?page=clock&theme=day&time=10:42:36&frozen=1&rain=soon"),
    ("weather-clock-rain-now-night", "?page=clock&theme=night&time=23:07:12&frozen=1&rain=now&code=63"),
    ("weather-page-day",    "?page=weather&theme=day&time=10:42:36&frozen=1"),
    ("weather-page-night",  "?page=weather&theme=night&time=23:07:12&frozen=1"),
    ("flights-day",         "?page=flights&theme=day&time=10:42:36&frozen=1&flights=6"),
    ("flights-night-card",  "?page=flights&theme=night&time=23:07:12&frozen=1&flights=6&fsel=1"),
    ("flights-day-noroute", "?page=flights&theme=day&time=10:42:36&frozen=1&flights=6&fsel=4&fmi=20"),
    ("flights-night-empty", "?page=flights&theme=night&time=23:07:12&frozen=1&flights=3&fnone=1"),
    ("weather-page-rain",   "?page=weather&theme=day&time=10:42:36&frozen=1&code=63&place=0"),
    ("weather-none",        "?page=weather&theme=day&time=10:42:36&frozen=1&wx=none"),
    ("weather-none-clock",  "?page=clock&theme=day&time=10:42:36&frozen=1&wx=none"),
    ("face-light-day",      "?page=clock&theme=day&time=10:42:36&frozen=1&face=light"),
    ("face-light-night",    "?page=clock&theme=night&time=23:07:12&frozen=1&face=light"),
    ("face-ring-day",       "?page=clock&theme=day&time=10:42:36&frozen=1&face=ring"),
    ("face-ring-night",     "?page=clock&theme=night&time=23:07:12&frozen=1&face=ring"),
    ("face-ring-night-amber", "?page=clock&theme=night&time=23:07:12&frozen=1&face=ring&tint=amber"),
    ("face-flip-night-amber", "?page=clock&theme=night&time=23:07:12&frozen=1&face=flip&tint=amber"),
    ("face-ring-rain",      "?page=clock&theme=day&time=10:42:36&frozen=1&face=ring&rain=soon"),
    ("face-light-rain-night", "?page=clock&theme=night&time=23:07:12&frozen=1&face=light&rain=now&code=63&tint=amber"),
    ("focus-idle",          "?page=focus&theme=day&time=10:42:36&frozen=1"),
    ("focus-run",           "?page=focus&theme=day&time=10:42:36&frozen=1&focus=run&fleft=848&ftotal=20"),
    ("focus-paused-night",  "?page=focus&theme=night&time=23:07:12&frozen=1&focus=pause&fleft=1250&ftotal=30"),
    ("focus-done",          "?page=focus&theme=day&time=10:42:36&frozen=1&focus=done&ftotal=20"),
    ("focus-chip-flip",     "?page=clock&theme=day&time=10:42:36&frozen=1&focus=run&fleft=848&ftotal=20"),
    ("focus-chip-light",    "?page=clock&theme=day&time=10:42:36&frozen=1&focus=run&fleft=848&ftotal=20&face=light"),
    ("focus-chip-ring-night", "?page=clock&theme=night&time=23:07:12&frozen=1&focus=run&fleft=848&ftotal=20&face=ring&tint=amber"),
    ("upnext-box-day",      "?page=now&theme=day&time=10:42:36&frozen=1&t=235&art=2"),
    ("upnext-box-night",    "?page=now&theme=night&time=23:07:12&frozen=1&t=236&art=3"),
    ("upnext-sheet",        "?page=now&theme=day&time=10:42:36&frozen=1&t=71&art=2&sheet=queue"),
    ("upnext-empty",        "?page=now&theme=day&time=10:42:36&frozen=1&t=235&art=2&queue=none"),
    ("lyrics-hidden",       "?page=lyrics&theme=day&time=10:42:36&frozen=1&t=71&art=2&playing=0"),
]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    pg = b.new_page(viewport={"width": 800, "height": 480})
    for name, q in shots:
        pg.goto(URL + q); pg.wait_for_timeout(1300)
        pg.screenshot(path=os.path.join(OUT, name + ".png"))
        print("wrote", name + ".png")
    # deterministic flip frames: 10:42:59 -> 10:43:00 (units digit 2->3), animations paused and scrubbed
    frames = []
    for theme in ("day", "night"):
        pg.goto(URL + "?page=clock&theme=%s&time=10:42:59&frozen=1" % theme); pg.wait_for_timeout(300)
        pg.evaluate("window.__tick('10:43:00')")
        pg.evaluate("document.getAnimations().forEach(a => a.pause())")
        fr = []
        for t in range(0, 661, 55):
            pg.evaluate("t => document.getAnimations().forEach(a => { a.currentTime = t; })", t)
            pg.wait_for_timeout(40)
            path = os.path.join(OUT, "_f_%s_%03d.png" % (theme, t))
            pg.screenshot(path=path)
            fr.append(Image.open(path).convert("RGB"))
        frames.append(fr)
    b.close()

# contact sheet (digits area only) and GIF
box = (60, 60, 740, 350)
for theme, fr in zip(("day", "night"), frames):
    pick = [fr[i] for i in (0, 2, 4, 6, 8, 10, 12)]
    w, h = (box[2]-box[0]) // 2, (box[3]-box[1]) // 2
    g = 10
    sheet = Image.new("RGB", (w * 4 + g * 5, h * 2 + g * 3), (120, 120, 120))
    for i, im in enumerate(pick):
        sheet.paste(im.crop(box).resize((w, h), Image.LANCZOS), (g + (i % 4) * (w + g), g + (i // 4) * (h + g)))
    sheet.save(os.path.join(OUT, "flip-frames-%s.png" % theme))
    fr[0].save(os.path.join(OUT, "flip-%s.gif" % theme), save_all=True, append_images=fr[1:] + [fr[-1]] * 6,
               duration=70, loop=0)
for f in glob.glob(os.path.join(OUT, "_f_*.png")):
    os.remove(f)
print("done ->", OUT)
