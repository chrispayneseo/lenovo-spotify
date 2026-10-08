# Clock UI design review (2026-10-08)

Theme experiments for the clock page. Nothing here ships: the themes are CSS/JS layered on the real
`apps/clock-ui/index.html` by `capture.py`, so layout and behaviour are unchanged.

- `themes/base.css`, `base.js`: shared glass recipe and SVG gradient defs
- `themes/a.css` Aurora (pastel, violet to rose), `b.css` Prism (saturated fields), `c.css` Obsidian (hairline, one accent)
- `capture.py`: renders every scene (36) per theme with Playwright/Chromium; `montage.py` builds contact sheets
- `audit.py`: measures text sizes, tap targets and contrast of the current UI
- `fetch_fonts.sh`: downloads Figtree/Sora/Inter locally (fonts and `out/` are git-ignored)

Recommendation: A (Aurora) with a flat "lite" mode (no blur) as the fallback for the MT8167S GPU, and fix the audit
items (12 px text, 4.4 mm tap targets, amber-night contrast) whichever look is chosen. Blur performance on the
device is unverified.

## Round two: art movements (2026-10-09)
`themes/flat.css` (shared flat-surface layer) plus `brutal.css`, `nouveau.css`, `deco.css`, `bauhaus.css`, `memphis.css`.
`capture.py --theme <name>` loads base + flat + theme for these (see `MOVEMENTS`). None use backdrop blur. They replace the
album-colour backdrops on the player pages with their own palette (the cover art stays).
Extra fonts come from `fetch_fonts.sh` (add space-mono, archivo-black, cormorant-garamond, poiret-one, josefin-sans, jost, lexend).
