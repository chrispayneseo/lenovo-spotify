#!/usr/bin/env python3
"""An animated preview of the weather animation (design/out/fx.gif): six kinds side by side, one clock page each.
    python3 apps/clock-ui/design/fx_gif.py [style]"""
import glob, io, os, sys
from PIL import Image
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "file://" + os.path.join(HERE, "..", "index.html")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
style = sys.argv[1] if len(sys.argv) > 1 else "classic"
KINDS = [(65, "night", "23:07:12"), (75, "day", "10:42:36"), (95, "night", "23:07:12"), (2, "night", "23:07:12"), (45, "day", "10:42:36"), (0, "day", "10:42:36")]
FR = 16
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    ctx = b.new_context(viewport={"width": 800, "height": 480}); pgs = []
    for code, th, tm in KINDS:
        pg = ctx.new_page(); pg.goto("%s?page=clock&theme=%s&time=%s&code=%d&style=%s&frozen=1" % (URL, th, tm, code, style)); pgs.append(pg)
    pgs[0].wait_for_timeout(1500)
    frames = []
    for f in range(FR):
        W = Image.new("RGB", (1200, 480))
        for i, pg in enumerate(pgs):
            im = Image.open(io.BytesIO(pg.screenshot(type="jpeg", quality=70))).convert("RGB").resize((400, 240), Image.LANCZOS)
            W.paste(im, ((i % 3) * 400, (i // 3) * 240))
        frames.append(W.convert("P", palette=Image.ADAPTIVE, colors=128)); pgs[0].wait_for_timeout(150)
out = os.path.join(HERE, "out", "fx.gif"); frames[0].save(out, save_all=True, append_images=frames[1:], duration=150, loop=0, optimize=True); print(out, os.path.getsize(out))
