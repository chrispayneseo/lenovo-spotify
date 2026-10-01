#!/usr/bin/env bash
# Builds apps/updater/build/updater.apk (package com.chris.updater): the small, privileged, never-self-updated installer.
# Bakes the PUBLIC update key (~/work/clock-private/update_pub.der) and the public update URL (~/work/clock-private/update_url) as assets;
# neither is secret. Signed with the shared debug keystore (same cert as the clock app: required for the signature permission).
set -euo pipefail
cd "$(dirname "$0")"
BT=/usr/lib/android-sdk/build-tools/debian
AJ=/usr/lib/android-sdk/platforms/android-23/android.jar
KS=../signing/debug.keystore
D="${CLOCK_PRIVATE:-$HOME/work/clock-private}"
[ -f "$KS" ] || { echo "ABORT: $KS missing"; exit 1; }
[ -f "$D/update_pub.der" ] || { echo "ABORT: $D/update_pub.der missing (tools/update/keygen.sh)"; exit 1; }
[ -f "$D/update_url" ] || { echo "ABORT: $D/update_url missing (raw base URL of the public update repo)"; exit 1; }
rm -rf build; mkdir -p build/classes build/assets
cp "$D/update_pub.der" build/assets/update_pub.der
tr -d '\r\n ' < "$D/update_url" > build/assets/update_url
echo "update URL: $(cat build/assets/update_url)"
javac --release 8 -Xlint:-options -cp "$AJ" -d build/classes $(find src -name '*.java')
"$BT/dx" --dex --output=build/classes.dex build/classes
"$BT/aapt" package -f -M AndroidManifest.xml -I "$AJ" -A build/assets -F build/unsigned.apk
( cd build && "$BT/aapt" add unsigned.apk classes.dex >/dev/null )
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk
"$BT/apksigner" sign --v1-signing-enabled true --v2-signing-enabled true --ks "$KS" --ks-pass pass:android --key-pass pass:android --out build/updater.apk build/aligned.apk
"$BT/apksigner" verify -v build/updater.apk | head -3
"$BT/aapt" dump badging build/updater.apk | head -3
ls -l build/updater.apk; sha256sum build/updater.apk
