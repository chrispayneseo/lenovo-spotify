#!/bin/bash
# compiles and runs the clock's desktop Java tests
set -e
cd "$(cd "$(dirname "$0")/../../.." && pwd)"
J=${JSON_JAR:-/usr/share/java/json.jar}; A=${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar};      # override with JSON_JAR / ANDROID_JAR when the jars live elsewhere
ONLY_HOME=${ONLY_HOME:-}      # ONLY_HOME=1 runs just the HomeHealth test (needs only json.jar)
 rm -rf /tmp/cls && mkdir -p /tmp/cls
S=apps/clock/src/com/chris/hello
if [ -z "$ONLY_HOME" ]; then
javac --release 8 -nowarn -cp $J:$A -d /tmp/cls apps/clock/tests/SpotifyStartTest.java apps/clock/tests/SpotifyQueueTest.java $S/SpotifyStart.java $S/TokenSwap.java $S/Spotify.java 2>&1 | grep -E "error" && exit 1 || true
for t in SpotifyStartTest SpotifyQueueTest; do java -cp /tmp/cls:$J:$A com.chris.hello.$t 2>&1 | grep -v "^Picked up" | grep -E "FAIL|Exception" && exit 1 || true; done
echo "java tests ok: $(java -cp /tmp/cls:$J:$A com.chris.hello.SpotifyStartTest 2>&1 | grep -c '^ok') + $(java -cp /tmp/cls:$J:$A com.chris.hello.SpotifyQueueTest 2>&1 | grep -c '^ok')"
fi
javac --release 8 -nowarn -cp $J -d /tmp/cls apps/clock/tests/HomeHealthTest.java $S/HomeHealth.java 2>&1 | grep -E "error" && exit 1 || true
java -cp /tmp/cls:$J com.chris.hello.HomeHealthTest 2>&1 | grep -v "^Picked up" | grep -E "FAIL|Exception" && exit 1 || true
echo "home health tests ok: $(java -cp /tmp/cls:$J com.chris.hello.HomeHealthTest 2>&1 | grep -c '^ok')"
