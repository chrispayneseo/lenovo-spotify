#!/usr/bin/env bash
# Builds apps/hello/build/hello.apk with Ubuntu-packaged tools (no Android Studio):
#   sudo apt install -y aapt dalvik-exchange apksigner zipalign android-sdk-platform-23 default-jdk-headless
# Debug-signs with a throwaway keystore kept in apps/hello/build/ (git-ignored). Output is NOT a release build.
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
[ -f build/debug.keystore ] || keytool -genkeypair -keystore build/debug.keystore -storepass android -keypass android \
  -alias hello -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=hello debug" >/dev/null 2>&1
"$BT/apksigner" sign --v1-signing-enabled true --v2-signing-enabled true --ks build/debug.keystore --ks-pass pass:android --key-pass pass:android --out build/hello.apk build/aligned.apk
"$BT/apksigner" verify -v build/hello.apk | head -5
"$BT/aapt" dump badging build/hello.apk | head -8
ls -l build/hello.apk
