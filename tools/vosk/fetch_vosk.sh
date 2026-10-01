#!/usr/bin/env bash
# Fetch the Vosk speech-recognition library (Apache-2.0) from Maven Central and prepare what apps/clock/build.sh needs.
# Run on the Dell (needs curl, unzip, jar). Output in ~/work/vosk:  vosk-core.jar  jna.jar  libvosk.so  libjnidispatch.so
#   bash tools/vosk/fetch_vosk.sh
# vosk-core.jar holds only the core recogniser classes (org.vosk.LibVosk/Model/Recognizer/...), not the helper classes in
# org.vosk.android.* which use Java 8 lambdas that this project's dx toolchain cannot convert; we do our own recording.
set -euo pipefail
OUT="${VOSK_DIR:-$HOME/work/vosk}"
VOSK_URL=https://repo1.maven.org/maven2/com/alphacephei/vosk-android/0.3.75/vosk-android-0.3.75.aar
JNA_URL=https://repo1.maven.org/maven2/net/java/dev/jna/jna/5.13.0/jna-5.13.0.aar
VOSK_SHA=ab2f8b91ac8051561aa325546b35fed9a68b36b8121bac5c6fb927525c4adfad
JNA_SHA=3a03daf5a7212201c3a9b44f734dfc9babb3addcb5cbfa639f9f535e887925c0
mkdir -p "$OUT/dl" && cd "$OUT"
for t in curl unzip jar sha256sum; do command -v "$t" >/dev/null || { echo "ABORT: missing $t"; exit 1; }; done
fetch() { # url sha file
  [ -f "dl/$3" ] || curl -fsSL -o "dl/$3" "$1"
  echo "$2  dl/$3" | sha256sum -c - >/dev/null || { echo "ABORT: hash mismatch for $3"; exit 1; }
}
fetch "$VOSK_URL" "$VOSK_SHA" vosk.aar
fetch "$JNA_URL" "$JNA_SHA" jna.aar
rm -rf x && mkdir -p x/v x/j x/t
( cd x/v && unzip -q -o ../../dl/vosk.aar )
( cd x/j && unzip -q -o ../../dl/jna.aar )
( cd x/t && unzip -q -o ../v/classes.jar 'org/vosk/*' -x 'org/vosk/android/*' && jar cf "$OUT/vosk-core.jar" org )
cp x/j/classes.jar "$OUT/jna.jar"
cp x/v/jni/armeabi-v7a/libvosk.so "$OUT/libvosk.so"
cp x/j/jni/armeabi-v7a/libjnidispatch.so "$OUT/libjnidispatch.so"
ls -l "$OUT"/*.jar "$OUT"/*.so
sha256sum "$OUT"/*.jar "$OUT"/*.so
