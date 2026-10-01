#!/usr/bin/env bash
# Stage an oem_a image containing the built clock app (apps/clock/build/clock.apk). NO device access; dumps/ only READ.
#   bash scripts/stage_clock.sh
# Output in ~/work/stage_clock: oem_a.modified.bin (original oem_a dump + /app/com.chris.hello/app.apk = clock.apk).
# (stage_option1.sh also writes a vbmeta_a.patched.bin; ignore it, vbmeta_a is already patched on the device.)
set -euo pipefail
cd "$(dirname "$0")/.."
APK=apps/clock/build/clock.apk
[ -f "$APK" ] || { echo "ABORT: build it first: apps/clock/build.sh"; exit 1; }
export STAGE="${STAGE:-$HOME/work/stage_clock}" APK
# also place the patched librespot at /oem/app/com.chris.hello/librespot (mode 0755), if present
LR="${LIBRESPOT_BIN:-$HOME/work/librespot-patched/librespot.stripped}"
if [ -f "$LR" ]; then export EXTRA_FILE="$LR" EXTRA_NAME=librespot; fi
bash scripts/stage_option1.sh
echo; echo "== sha256 of the file you would write (paste this back):"; sha256sum "$STAGE/oem_a.modified.bin"
