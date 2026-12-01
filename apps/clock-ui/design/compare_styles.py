#!/usr/bin/env python3
"""Checks that the built-in looks (?style=aurora|prism|obsidian) render like the design mock-ups (design/out/<a|b|c>-<scene>.jpg).
Prints the mean absolute pixel difference per scene (0 = identical); anything above ~6 deserves a look.
    python3 apps/clock-ui/design/compare_styles.py [scene,scene,...]"""
import os, sys, io
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import capture as c
MAP = {"aurora": "a", "prism": "b", "obsidian": "c"}
only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=c.chrome, args=["--no-sandbox"]) if c.chrome else p.chromium.launch()
    ctx = b.new_context(viewport={"width": 800, "height": 480}, device_scale_factor=1.5)
    for style, t in MAP.items():
        for sid, group, q, run in c.SCENES:
            if only and sid not in only: continue
            ref = os.path.join(HERE, "out", "%s-%s.jpg" % (t, sid))
            if not os.path.exists(ref): continue
            pg = ctx.new_page(); pg.goto(c.URL + "?" + q + "&style=" + style)
            pg.evaluate("document.fonts.ready.then(() => 1)"); pg.wait_for_timeout(1200)
            if run: pg.evaluate(run)
            pg.wait_for_timeout(500)
            im = Image.open(io.BytesIO(pg.screenshot(type="jpeg", quality=88))).convert("RGB")
            r = Image.open(ref).convert("RGB")
            d = ImageChops.difference(im, r).convert("L"); m = sum(d.getdata()) / (d.size[0] * d.size[1])
            print("%-9s %-18s %.2f" % (style, sid, m)); pg.close()
