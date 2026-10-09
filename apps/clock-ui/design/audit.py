#!/usr/bin/env python3
"""Measures the CURRENT UI (index.html, preview data): text sizes, touch-target sizes and text contrast, converted to physical units for the
clock's 4-inch 800x480 screen (about 0.109 mm per CSS pixel). Writes design/out/audit.json and prints a summary.
    python3 apps/clock-ui/design/audit.py"""
import glob, json, math, os
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "file://" + os.path.join(HERE, "..", "index.html")
chrome = (glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome") or [None])[0]
MM = 4 * 25.4 * 800 / math.hypot(800, 480) / 800           # millimetres per CSS pixel on a 4" 800x480 panel
PAGES = [("clock-flip", "page=clock&frozen=1&focus=run&fleft=848&ftotal=20&rain=soon"), ("now-playing", "page=now&frozen=1&t=235&art=2"), ("lyrics", "page=lyrics&frozen=1&t=72&art=1"),
         ("focus", "page=focus&frozen=1"), ("weather", "page=weather&frozen=1"), ("deck", "page=deck&frozen=1&dock=personal"), ("panel", "page=clock&frozen=1&panel=1"),
         ("football", "page=football&frozen=1"), ("devices-sheet", "page=now&frozen=1&t=71&art=2&sheet=1"), ("queue-sheet", "page=now&frozen=1&t=71&art=2&sheet=queue")]
JS = r"""() => {
  function vis(e) { var r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05 && r.right > 0 && r.left < 800 && r.bottom > 0 && r.top < 480; }
  var texts = [], taps = [];
  document.querySelectorAll('body *').forEach(function (e) {
    if (!vis(e)) return;
    var own = ''; e.childNodes.forEach(function (n) { if (n.nodeType === 3) own += n.textContent; });
    own = own.trim();
    var s = getComputedStyle(e), r = e.getBoundingClientRect();
    if (own.length > 1 && !e.closest('#logview')) { var par = e; var vo = 1; while (par && par !== document.body) { vo *= +getComputedStyle(par).opacity; par = par.parentElement; }
      texts.push({t: own.slice(0, 28), px: parseFloat(s.fontSize), w: +s.fontWeight, id: e.id || e.className || e.tagName, op: +vo.toFixed(2)}); }
    var sel = e.matches('button,.dev,.qr,.fp,.dkb,.cpt,.cpa,.fb,.btn,#vslider,.cps,#prog,#micbtn,#devbtn,#qbtn,#dots');
    var ex = {t: 0, b: 0, l: 0, r: 0}, ps = getComputedStyle(e, '::before');      // an invisible ::before that grows the touchable area
    if (ps.content !== 'none' && ps.position === 'absolute') { ex.t = -Math.min(0, parseFloat(ps.top) || 0); ex.b = -Math.min(0, parseFloat(ps.bottom) || 0); ex.l = -Math.min(0, parseFloat(ps.left) || 0); ex.r = -Math.min(0, parseFloat(ps.right) || 0); }
    r = {width: r.width + ex.l + ex.r, height: r.height + ex.t + ex.b};
    if (sel && !e.closest('#logview') && !/^log/.test(e.id)) taps.push({id: e.id || e.className || e.tagName, w: Math.round(r.width), h: Math.round(r.height), label: (e.textContent || '').trim().slice(0, 18)});
  });
  return {texts: texts, taps: taps};
}"""

def lum(c):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])
def ratio(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)
def hexrgb(h):
    h = h.lstrip('#')
    if len(h) == 3: h = ''.join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

out = {"mm_per_px": MM, "pages": {}, "contrast": {}}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
    for name, q in PAGES:
        pg = b.new_page(viewport={"width": 800, "height": 480})
        pg.goto(URL + "?" + q + "&theme=day&time=10:42:36"); pg.wait_for_timeout(1500)
        out["pages"][name] = pg.evaluate(JS); pg.close()
    pg = b.new_page(viewport={"width": 800, "height": 480}); pg.goto(URL + "?page=clock&frozen=1&time=10:42"); pg.wait_for_timeout(500)
    for look, theme, tint in (("day", "day", ""), ("night", "night", ""), ("night amber", "night", "amber")):
        pg.evaluate("(a) => { document.documentElement.setAttribute('data-theme', a[0]); document.documentElement.setAttribute('data-tint', a[1]); }", [theme, tint]); pg.wait_for_timeout(700)
        v = pg.evaluate("() => { var s = getComputedStyle(document.documentElement); return {bg: s.getPropertyValue('--bg').trim(), fg: s.getPropertyValue('--fg').trim(), muted: s.getPropertyValue('--muted').trim(), line: s.getPropertyValue('--line').trim()}; }")
        out["contrast"][look] = v
    b.close()

def mm(px): return round(px * MM, 1)
print("mm per CSS px: %.3f" % MM)
tiny = {}
for name, d in out["pages"].items():
    ts = [t for t in d["texts"] if t["op"] > 0.3]
    small = sorted({(t["px"], t["t"]) for t in ts if t["px"] < 16})
    tiny[name] = small
    mins = min([t["px"] for t in ts] or [0])
    print("%-14s smallest text %4.0f px (%.1f mm); %d text items under 16 px" % (name, mins, mm(mins), len(small)))
print("\ntouch targets under 7.5 mm (68 px) on the short side:")
for name, d in out["pages"].items():
    for t in d["taps"]:
        m = min(t["w"], t["h"])
        if m < 68 and t["id"] != "dots": print("  %-13s %-22s %3d x %3d px  = %.1f x %.1f mm  %s" % (name, str(t["id"])[:22], t["w"], t["h"], mm(t["w"]), mm(t["h"]), t["label"]))
print("\ncontrast of muted text on the page background:")
for look, v in out["contrast"].items():
    try:
        bg, fg, mu = hexrgb(v["bg"]) if v["bg"].startswith("#") else (0, 0, 0), hexrgb(v["fg"]), hexrgb(v["muted"])
        out["contrast"][look]["ratio_fg"] = round(ratio(fg, bg), 2); out["contrast"][look]["ratio_muted"] = round(ratio(mu, bg), 2)
        print("  %-12s text %s on %s = %.1f:1 ; muted %s = %.1f:1" % (look, v["fg"], v["bg"], ratio(fg, bg), v["muted"], ratio(mu, bg)))
    except Exception as e:
        print("  ", look, v, e)
out["tiny"] = {k: [list(x) for x in v] for k, v in tiny.items()}
json.dump(out, open(os.path.join(HERE, "out", "audit.json"), "w"), indent=1)
