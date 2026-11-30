#!/bin/bash
# compiles and runs the clock's desktop Java tests
set -e
cd "$(cd "$(dirname "$0")/../../.." && pwd)"
J=/usr/share/java/json.jar; A=/usr/lib/android-sdk/platforms/android-23/android.jar; rm -rf /tmp/cls && mkdir -p /tmp/cls
S=apps/clock/src/com/chris/hello
javac --release 8 -nowarn -cp $J:$A -d /tmp/cls apps/clock/tests/SpotifyStartTest.java apps/clock/tests/SpotifyQueueTest.java $S/SpotifyStart.java $S/TokenSwap.java $S/Spotify.java 2>&1 | grep -E "error" && exit 1 || true
for t in SpotifyStartTest SpotifyQueueTest; do java -cp /tmp/cls:$J:$A com.chris.hello.$t 2>&1 | grep -v "^Picked up" | grep -E "FAIL|Exception" && exit 1 || true; done
echo "java tests ok: $(java -cp /tmp/cls:$J:$A com.chris.hello.SpotifyStartTest 2>&1 | grep -c '^ok') + $(java -cp /tmp/cls:$J:$A com.chris.hello.SpotifyQueueTest 2>&1 | grep -c '^ok')"
