#!/usr/bin/env bash
# Runs every automated check in the repo: the Dell service tests (Python), the page tests (headless Chromium via Playwright)
# and the Java unit tests on a desktop JVM. No device, no Wi-Fi credentials, no secrets needed.
#   bash tools/run_tests.sh            # everything
#   SKIP_UI=1 bash tools/run_tests.sh  # without the (slow, ~3 min) browser tests
# Java checks need two jars, downloaded once into ~/.cache/clock-tests (org.json and an Android 8.1 API jar, SHA-256 pinned below).
set -uo pipefail
cd "$(dirname "$0")/.."
CACHE="${CLOCK_TEST_CACHE:-$HOME/.cache/clock-tests}"; mkdir -p "$CACHE"
fail=0
run() { echo; echo "== $*"; "$@" || { echo "FAILED: $*"; fail=1; }; }

# every Python test next to the Dell-side tools (voice, football, agenda, deck agent)
for t in $(find tools -name 'test_*.py' | sort); do run python3 "$t"; done

if [ "${SKIP_UI:-0}" != 1 ]; then
  python3 -c "import playwright" 2>/dev/null || pip install --quiet playwright
  for t in $(ls apps/clock-ui/tests/test_*.py | sort); do run python3 "$t"; done
fi

fetch() { # url sha256 file
  [ -f "$3" ] && echo "$2  $3" | sha256sum -c --quiet - 2>/dev/null && return 0
  for i in 1 2 3 4; do curl -fsSL -m 300 -o "$3" "$1" && echo "$2  $3" | sha256sum -c --quiet - 2>/dev/null && return 0; sleep $((i * 15)); done
  return 1
}
JSON="$CACHE/json-20231013.jar"; ANDROID="$CACHE/android-all-8.1.0.jar"
if fetch https://repo1.maven.org/maven2/org/json/json/20231013/json-20231013.jar 0f18192df289114e17aa1a0d0a7f8372cc9f5c7e4f7e39adcf8906fe714fa7d3 "$JSON" \
   && fetch https://repo1.maven.org/maven2/org/robolectric/android-all/8.1.0-robolectric-4611349/android-all-8.1.0-robolectric-4611349.jar 01b3364bc0b4ca099929aa4d818529c7ec05e18b9e4c1e667f99955b16ae19b4 "$ANDROID"; then
  OUT="$(mktemp -d)"
  javac --release 8 -nowarn -cp "$JSON:$ANDROID" -d "$OUT" $(ls apps/clock/tests/*.java | grep -v DeckTest.java) $(find apps/clock/src -name '*.java') 2>&1 | grep -v '^Picked up'
  echo "(DeckTest.java is skipped here: it needs hand-written Android stubs that are not in the repo, see apps/clock/README.md)"
  for f in $(ls apps/clock/tests/*Test.java | grep -v DeckTest.java); do run java -cp "$OUT:$JSON:$ANDROID" com.chris.hello.$(basename "$f" .java); done
  OUT2="$(mktemp -d)"
  javac --release 8 -nowarn -cp "$ANDROID" -d "$OUT2" apps/updater/src/com/chris/updater/*.java apps/updater/tests/*.java 2>&1 | grep -v '^Picked up'
  run java -cp "$OUT2" com.chris.updater.HealthClockTest
else
  echo "Java checks SKIPPED: could not download the test jars"; fail=1
fi
echo; [ $fail = 0 ] && echo "ALL CHECKS PASSED" || echo "SOME CHECKS FAILED"
exit $fail
