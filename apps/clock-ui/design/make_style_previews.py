#!/usr/bin/env python3
"""Writes the style chooser previews: apps/clock-ui/styles/<classic|aurora|prism|obsidian>-<day|night>.jpg (a screenshot of the flip clock).
    python3 apps/clock-ui/design/make_style_previews.py"""
import glob, io, os, sys
from PIL import Image
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "file://" + os.path.join(HERE, "..", "index.html")
OUT = os.path.join(HERE, "..", "styles"); os.makedirs(OUT, exist_ok=True)
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    ctx = b.new_context(viewport={"width": 800, "height": 480}, device_scale_factor=1)
    for style in ("classic", "aurora", "prism", "obsidian"):
        for look, t in (("day", "10:42:36"), ("night", "23:07:12")):
            pg = ctx.new_page(); pg.goto("%s?page=clock&theme=%s&time=%s&frozen=1&style=%s" % (URL, look, t, style))
            pg.evaluate("document.fonts.ready.then(() => 1)"); pg.wait_for_timeout(1000)
            im = Image.open(io.BytesIO(pg.screenshot(type="png"))).convert("RGB").resize((296, 178), Image.LANCZOS)
            im.save(os.path.join(OUT, "%s-%s.jpg" % (style, look)), quality=78); pg.close()
print(sorted(os.listdir(OUT)))
