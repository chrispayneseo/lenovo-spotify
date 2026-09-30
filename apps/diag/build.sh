#!/usr/bin/env bash
# Builds apps/diag/build/diag.apk with Ubuntu-packaged tools (no Android Studio):
#   sudo apt install -y aapt dalvik-exchange apksigner zipalign android-sdk-platform-23 default-jdk-headless
# Reuses the v1 debug key in apps/hello/build/debug.keystore (git-ignored; same key so the package upgrades cleanly). Output is NOT a release build.
set -euo pipefail
cd "$(dirname "$0")"
BT=/usr/lib/android-sdk/build-tools/debian
AJ=/usr/lib/android-sdk/platforms/android-23/android.jar
rm -rf build/classes build/*.apk build/classes.dex; mkdir -p build/classes
javac --release 8 -Xlint:-options -cp "$AJ" -d build/classes $(find src -name '*.java')
"$BT/dx" --dex --output=build/classes.dex build/classes
"$BT/aapt" package -f -M AndroidManifest.xml -I "$AJ" -F build/unsigned.apk
( cd build && "$BT/aapt" add unsigned.apk classes.dex >/dev/null )
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk
[ -f ../hello/build/debug.keystore ] || { echo "ABORT: ../hello/build/debug.keystore missing (must reuse the v1 key)"; exit 1; }
"$BT/apksigner" sign --v1-signing-enabled true --v2-signing-enabled true --ks ../hello/build/debug.keystore --ks-pass pass:android --key-pass pass:android --out build/diag.apk build/aligned.apk
"$BT/apksigner" verify -v build/diag.apk | head -5
"$BT/aapt" dump badging build/diag.apk | head -8
ls -l build/diag.apk
