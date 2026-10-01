#!/usr/bin/env bash
# One-shot: config (asks for Wi-Fi name/password), build the APK, stage oem_a.modified.bin, run the staged-image checks.
# Nothing here writes to the clock. Run from anywhere:  bash scripts/rebuild_clock.sh
# Prerequisites: git pull already done; ~/work/librespot-cache/credentials.json and ~/work/librespot-patched/librespot.stripped exist.
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "ABORT: $*"; exit 1; }

[ -f "$HOME/work/librespot-patched/librespot.stripped" ] || die "missing ~/work/librespot-patched/librespot.stripped (run apps/speaker/build_patched_librespot.sh)"
[ -f "$HOME/work/librespot-cache/credentials.json" ] || die "missing ~/work/librespot-cache/credentials.json (the one-off librespot login, see apps/speaker/README.md)"

echo "== Wi-Fi details (typed here, not stored anywhere except the private config)"
read -r -p "Wi-Fi name (SSID): " SSID
read -r -s -p "Wi-Fi password (hidden while typing): " PSK; echo
read -r -p "Is the network name hidden? [y/N]: " HID
[ -n "$SSID" ] || die "empty SSID"
ARGS=(--ssid "$SSID" --psk "$PSK")
# optional: base URL of the public update repo (one line in ~/work/clock-private/update_url, e.g. https://raw.githubusercontent.com/OWNER/REPO/main)
if [ -f "$HOME/work/clock-private/update_url" ]; then ARGS+=(--update-url "$(tr -d '\n' < "$HOME/work/clock-private/update_url")"); echo "(update URL: $(cat "$HOME/work/clock-private/update_url"))"; fi
case "${HID:-n}" in y|Y) ARGS+=(--hidden);; esac

echo; echo "== 1/4 config"
python3 apps/clock/make_config.py "${ARGS[@]}"

echo; echo "== 2/4 build"
apps/clock/build.sh 2>&1 | grep -E "librespot bundled|WARNING|versionCode|clock.apk|ABORT|error" || true
unzip -l apps/clock/build/clock.apk | grep -E "config.json|index.html|classes.dex|librespot"

echo; echo "== 3/4 stage the oem_a image"
bash scripts/stage_clock.sh 2>&1 | tail -16

echo; echo "== 4/4 checks on the staged image (read-only)"
IMG="$HOME/work/stage_clock/oem_a.modified.bin"
e2fsck -fn "$IMG" >/tmp/fsck.out 2>&1 && echo "fsck: clean (exit 0)" || { cat /tmp/fsck.out; die "fsck not clean"; }
debugfs -R "dump /app/com.chris.hello/librespot /tmp/librespot.check" "$IMG" >/dev/null 2>&1
debugfs -R "dump /app/com.chris.hello/app.apk /tmp/app.check" "$IMG" >/dev/null 2>&1
echo "librespot in image: $(sha256sum /tmp/librespot.check | cut -d' ' -f1)"
echo "app.apk in image:   $(sha256sum /tmp/app.check | cut -d' ' -f1)"
echo "app.apk built:      $(sha256sum apps/clock/build/clock.apk | cut -d' ' -f1)"
echo
echo "IMAGE TO WRITE: $(sha256sum "$IMG")"
echo "== done. Nothing was written to the clock. Paste everything above (it contains no passwords) back to Claude."
