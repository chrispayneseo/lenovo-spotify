#!/usr/bin/env python3
"""Cheap lint for apps/clock-ui/index.html: no name may be declared twice at the top level of the page's script (a second `var X =` silently
replaces the first one: that is how the panel's icon table once overwrote the device icon and every device row showed "[object Object]").
    python3 apps/clock-ui/tests/test_lint.py
"""
import collections, os, re, sys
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
print("RESULT: " + ("all checks passed" if not bad else "FAILED"))
sys.exit(1 if bad else 0)
