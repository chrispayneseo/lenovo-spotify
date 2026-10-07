#!/usr/bin/env python3
"""Find which app in an ext4 image (system_a, oem_a, vendor_a ...) contains some text, e.g. the words on a screen.
Read-only: dumps every .apk under the given folders with debugfs into a temp dir, then searches the resources, manifest and dex strings
(UTF-8 and UTF-16LE). Usage:
  python3 tools/find_in_image.py <image> "Google Home" [/system/app /system/priv-app /app /priv-app]
Prints, per matching APK: package-ish name, file, which entry matched."""
import os, re, subprocess, sys, tempfile, zipfile

def debugfs(img, cmd):
    return subprocess.run(["debugfs", "-R", cmd, img], capture_output=True, text=True).stdout

def walk(img, d):
    for line in debugfs(img, "ls -p " + d).splitlines():
        p = line.split("/")
        if len(p) < 7 or p[5] in ("", ".", ".."): continue
        name, mode = p[5], p[2]
        if mode.startswith(("04", "4")): yield from walk(img, d + "/" + name)
        else: yield d + "/" + name

def main():
    if len(sys.argv) < 3: sys.exit(__doc__)
    img, needle = sys.argv[1], sys.argv[2]
    roots = sys.argv[3:] or ["/system/app", "/system/priv-app", "/app", "/priv-app", "/system/system/app", "/system/system/priv-app"]
    needle = needle.lower()                    # case-insensitive (ASCII)
    pats = [needle.encode("utf-8"), needle.encode("utf-16-le")]
    tmp = tempfile.mkdtemp(prefix="findimg-")
    hits = 0; seen = 0
    for root in roots:
        for path in walk(img, root):
            if not (path.endswith(".apk") or path.endswith(".jar")): continue
            seen += 1
            out = os.path.join(tmp, "x.apk")
            if os.path.exists(out): os.remove(out)
            debugfs(img, 'dump "%s" %s' % (path, out))
            if not os.path.exists(out): continue
            try:
                z = zipfile.ZipFile(out)
            except Exception as e:
                print("(cannot read %s: %s)" % (path, e)); continue
            matched = []
            for n in z.namelist():
                if n == "resources.arsc" or n == "AndroidManifest.xml" or n.endswith(".dex") or n.endswith(".html") or n.endswith(".js") or n.endswith(".json") or (n.startswith("res/") and n.endswith(".xml")):
                    try: data = z.read(n)
                    except Exception: continue
                    low = data.lower()
                    if any(p in low for p in pats): matched.append(n)
            if matched:
                hits += 1
                print("MATCH %s   (%s)" % (path, ", ".join(matched[:4])))
    print("searched %d APKs, %d with a match for %r (temp dir %s)" % (seen, hits, needle, tmp))

main()
