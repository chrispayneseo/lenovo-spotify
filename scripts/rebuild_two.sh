#!/usr/bin/env bash
# Two-package build for the Dell: clock app (with the existing private config) + privileged updater + staged system_a image.
# No prompts (uses ~/work/clock-private/config.json, update_pub.der and update_url that already exist). Nothing is written to the clock.
#   git pull && bash scripts/rebuild_two.sh
set -euo pipefail
cd "$(dirname "$0")/.."
D="$HOME/work/clock-private"
for f in config.json update_pub.der update_url; do [ -f "$D/$f" ] || { echo "ABORT: missing $D/$f"; exit 1; }; done
ADBK="${ADB_PUB:-$HOME/.android/adbkey.pub}"
if [ -f "$ADBK" ]; then echo "(ADB key found: $ADBK -> the image will include ADB over Wi-Fi)"; export ADB_PUB="$ADBK"
else echo "NOTE: no ADB key at $ADBK, the image will be built WITHOUT ADB over Wi-Fi."; echo "      To include it:  sudo apt install adb   then   adb keygen ~/.android/adbkey   then rerun this script."; fi
echo "== 1/3 clock app (config baked in: the APK contains secrets, never share it)"
apps/clock/build.sh 2>&1 | grep -E "librespot|Vosk|update public|versionCode|clock.apk|WARNING|ABORT|error" || true
unzip -l apps/clock/build/clock.apk | grep -E "config.json|update_pub|classes.dex|\.so$"
echo; echo "== 2/3 updater"
apps/updater/build.sh 2>&1 | tail -6
echo; echo "== 3/3 stage system_a.two.bin"
bash scripts/stage_system_two.sh 2>&1 | tail -32
echo
echo "IMAGE TO WRITE: $(sha256sum "$HOME/work/stage_two/system_a.two.bin")"
echo "== done. Nothing was written to the clock. Paste everything above (it contains no passwords) back to Claude."
