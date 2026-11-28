#!/usr/bin/env python3
"""Contact sheet of one theme's captures: python3 montage.py <theme> [columns] [out.jpg]"""
import glob, os, sys
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
theme = sys.argv[1]; cols = int(sys.argv[2]) if len(sys.argv) > 2 else 6
files = sorted(glob.glob(os.path.join(HERE, "out", theme + "-*.jpg")))
sys.path.insert(0, HERE)
from capture import SCENES
order = [s[0] for s in SCENES]
files.sort(key=lambda f: order.index(os.path.basename(f)[len(theme) + 1:-4]) if os.path.basename(f)[len(theme) + 1:-4] in order else 99)
tw, th = 360, 216
rows = (len(files) + cols - 1) // cols
sheet = Image.new("RGB", (cols * (tw + 8) + 8, rows * (th + 26) + 8), (40, 40, 44))
d = ImageDraw.Draw(sheet)
for i, f in enumerate(files):
    im = Image.open(f).convert("RGB").resize((tw, th), Image.LANCZOS)
    x, y = 8 + (i % cols) * (tw + 8), 8 + (i // cols) * (th + 26)
    sheet.paste(im, (x, y + 16)); d.text((x, y + 2), os.path.basename(f)[len(theme) + 1:-4], fill=(220, 220, 220))
out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "out", "sheet-%s.jpg" % theme)
sheet.save(out, quality=88); print(out, sheet.size)
