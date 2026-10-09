#!/usr/bin/env python3
"""Cheap lint for apps/clock-ui/index.html: no name may be declared twice at the top level of the page's script (a second `var X =` silently
replaces the first one: that is how the panel's icon table once overwrote the device icon and every device row showed "[object Object]").
    python3 apps/clock-ui/tests/test_lint.py
"""
import collections, os, re, subprocess, sys
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "index.html")).read()
script = src[src.index("<script>"):src.rindex("</script>")]
seen = collections.defaultdict(list)
for i, line in enumerate(script.split("\n"), 1):
    m = re.match(r"^  (?:var|function)\s+([A-Za-z_$][\w$]*)", line)          # exactly two spaces: a declaration at the top level of the IIFE
    if m: seen[m.group(1)].append(i)
    for extra in re.findall(r"^  var [^;]*?,\s*([A-Za-z_$][\w$]*)\s*=", line):  # var a = 1, b = 2;
        seen[extra].append(i)
bad = {k: v for k, v in seen.items() if len(v) > 1}
print("top-level names declared more than once:", bad if bad else "none")
stale = subprocess.call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "design", "build_styles.py"), "--check"]) != 0
print("generated looks block up to date with design/themes:", "NO, run apps/clock-ui/design/build_styles.py" if stale else "yes")
fonts = set(re.findall(r"url\(fonts/([\w-]+\.woff2)\)", src)); missing = [f for f in sorted(fonts) if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fonts", f))]
print("bundled font files referenced but missing:", missing if missing else "none")
imgs = ["styles/%s-%s.jpg" % (k, l) for k in ("classic", "aurora", "prism", "obsidian") for l in ("day", "night")]
nopic = [i for i in imgs if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", i))]
print("style preview pictures missing:", nopic if nopic else "none")
ok = not bad and not stale and not missing and not nopic
print("RESULT: " + ("all checks passed" if ok else "FAILED"))
sys.exit(0 if ok else 1)
