#!/usr/bin/env python3
"""Contact sheet of the weather animations: one frame of the clock page per weather kind (design/out/fx-sheet.jpg).
    python3 apps/clock-ui/design/fx_sheet.py [style]"""
import glob, io, os, sys
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "file://" + os.path.join(HERE, "..", "index.html")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
style = sys.argv[1] if len(sys.argv) > 1 else "classic"
KINDS = [("clear day", 0, "day", ""), ("clear night", 0, "night", ""), ("mostly clear", 1, "day", ""), ("partly cloudy night", 2, "night", ""), ("overcast", 3, "day", ""), ("fog", 45, "day", ""),
         ("drizzle", 53, "day", ""), ("freezing drizzle", 57, "night", ""), ("light rain", 61, "day", ""), ("rain", 63, "night", ""), ("heavy rain", 65, "day", ""), ("freezing rain", 67, "night", ""),
         ("light snow", 71, "day", ""), ("snow", 73, "night", ""), ("heavy snow", 75, "day", ""), ("thunder", 95, "night", ""), ("thunder + hail", 99, "day", ""), ("windy clear", 0, "day", "&wind=30")]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    ctx = b.new_context(viewport={"width": 800, "height": 480}); ims = []
    for name, code, th, extra in KINDS:
        pg = ctx.new_page(); pg.goto("%s?page=clock&theme=%s&time=%s&code=%d&style=%s%s" % (URL, th, "10:42:36" if th == "day" else "23:07:12", code, style, extra))
        pg.wait_for_timeout(1700); ims.append((name, Image.open(io.BytesIO(pg.screenshot())).convert("RGB").resize((400, 240)))); pg.close()
cols = 3; rows = (len(ims) + cols - 1) // cols
S = Image.new("RGB", (cols * 408 + 8, rows * 262 + 8), (40, 40, 44)); d = ImageDraw.Draw(S)
for i, (n, im) in enumerate(ims):
    x, y = 8 + (i % cols) * 408, 8 + (i // cols) * 262
    S.paste(im, (x, y + 18)); d.text((x, y + 3), n, fill=(230, 230, 230))
out = os.path.join(HERE, "out", "fx-sheet.jpg"); S.save(out, quality=88); print(out)
