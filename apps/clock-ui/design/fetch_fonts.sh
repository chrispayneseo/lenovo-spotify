#!/usr/bin/env bash
# Fetches the open-source (OFL) fonts the design mockups use into apps/clock-ui/design/fonts/ (git-ignored).
# Needs node/npm. Files are named <family>-<weight>.woff2 and picked up by capture.py.
set -euo pipefail
cd "$(dirname "$0")"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
( cd "$T" && npm init -y >/dev/null && npm install --silent @fontsource/roboto @fontsource/figtree @fontsource/sora @fontsource/inter @fontsource/inter-tight @fontsource/outfit @fontsource/manrope @fontsource/space-mono @fontsource/archivo-black @fontsource/cormorant-garamond @fontsource/poiret-one @fontsource/josefin-sans @fontsource/jost @fontsource/lexend )
mkdir -p fonts
for spec in roboto:300,400,500,700 figtree:300,400,500,600,700,800 sora:300,400,600,700 inter:300,400,500,600,700 inter-tight:500,600,700,800 outfit:300,400,500,600,700 manrope:400,500,600,700,800 space-mono:400,700 archivo-black:400 cormorant-garamond:400,500,600,700 poiret-one:400 josefin-sans:300,400,600,700 jost:300,400,500,600,700,800 lexend:300,400,500,600,700; do
  fam="${spec%%:*}"; for w in $(echo "${spec#*:}" | tr ',' ' '); do
    cp "$T/node_modules/@fontsource/$fam/files/$fam-latin-$w-normal.woff2" "fonts/$fam-$w.woff2"
  done
done
ls fonts | wc -l
