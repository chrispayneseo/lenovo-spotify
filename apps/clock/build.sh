#!/usr/bin/env bash
# Builds apps/clock/build/clock.apk (package com.chris.hello, versionCode 3) with Ubuntu-packaged tools:
#   sudo apt install -y aapt dalvik-exchange apksigner zipalign android-sdk-platform-23 default-jdk-headless
# Bakes ~/work/clock-private/config.json (Wi-Fi + Spotify refresh token; make with make_config.py) into the APK as
# assets/config.json. Such an APK contains SECRETS: build/ is git-ignored, never commit or share it.
# NO_CONFIG=1 builds a secret-free APK (UI only, no Wi-Fi/Spotify) for testing.
# Signed with apps/signing/debug.keystore (throwaway debug key, same cert as apps/hello and apps/diag) so the package upgrades cleanly. Not a release build.
set -euo pipefail
cd "$(dirname "$0")"
BT=/usr/lib/android-sdk/build-tools/debian
AJ=/usr/lib/android-sdk/platforms/android-23/android.jar
KS=../signing/debug.keystore
CFG="${CONFIG:-$HOME/work/clock-private/config.json}"
[ -f "$KS" ] || { echo "ABORT: $KS missing (must reuse the v1 key; apps/signing/debug.keystore is a throwaway debug key, same cert as apps/hello)"; exit 1; }
rm -rf build/classes build/assets build/*.apk build/classes.dex; mkdir -p build/classes build/assets
cp ../clock-ui/index.html build/assets/index.html
if [ "${NO_CONFIG:-0}" = 1 ]; then echo "(building WITHOUT config: no Wi-Fi/Spotify)";
else [ -f "$CFG" ] || { echo "ABORT: $CFG missing. Run: python3 make_config.py --ssid ... --psk ...  (or NO_CONFIG=1)"; exit 1; }
  cp "$CFG" build/assets/config.json; fi
LR="${LIBRESPOT_BIN:-$HOME/work/librespot-patched/librespot.stripped}"   # built by apps/speaker/build_patched_librespot.sh
if [ -f "$LR" ]; then cp "$LR" build/assets/librespot && echo "(librespot bundled as asset: $(sha256sum "$LR" | cut -c1-12)...)"; else echo "(WARNING: no patched librespot at $LR, the speaker will not work)"; fi
javac --release 8 -Xlint:-options -cp "$AJ" -d build/classes $(find src -name '*.java')
"$BT/dx" --dex --output=build/classes.dex build/classes
"$BT/aapt" package -f -M AndroidManifest.xml -I "$AJ" -A build/assets -F build/unsigned.apk
( cd build && "$BT/aapt" add unsigned.apk classes.dex >/dev/null )
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk
"$BT/apksigner" sign --v1-signing-enabled true --v2-signing-enabled true --ks "$KS" --ks-pass pass:android --key-pass pass:android --out build/clock.apk build/aligned.apk
"$BT/apksigner" verify -v build/clock.apk | head -5
"$BT/aapt" dump badging build/clock.apk | head -8
ls -l build/clock.apk; sha256sum build/clock.apk
