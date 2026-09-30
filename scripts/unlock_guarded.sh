#!/usr/bin/env bash
# Guarded AVB unlock helper for the Lenovo Smart Clock (CD-24501F).
#
#   bash scripts/unlock_guarded.sh --check   read-only pre-flight; sends NOTHING that writes
#   bash scripts/unlock_guarded.sh           pre-flight, then 3 separately confirmed WRITE steps
#
# Each write step prints the exact command and needs you to type exactly:  yes
# (CLAUDE.md rules 1 and 4). Sequence = the XDA bundle's Unlock_batch.bat, minus the factory-digest clearing:
#   1. at_auth_unlock.py  (fastboot oem at-get-vboot-unlock-challenge, get_staged, stage, oem at-unlock-vboot, getvar)
#   2. fastboot set_active a
#   3. fastboot reboot
# Undo (Lock_batch.bat): fastboot oem at-lock-vboot!  ->  fastboot set_active b  ->  fastboot reboot
# The clock must ALREADY be in fastboot (hold Vol+ while adding power) before you run this.
set -u

AVB_DIR="${AVB_DIR:-$HOME/work/avb}"
UNLOCK_PY="${UNLOCK_PY:-$AVB_DIR/at_auth_unlock.py}"
CREDS="${CREDS:-$AVB_DIR/extracted/cube_unlock_credentials_v2.zip}"
EXPECT_SHA="${EXPECT_SHA:-c8b80e702323edac72b49910646f053f9d74738b272d88e3ccf6a9decaaf50cf}"
TTY_IN="${TTY_IN:-/dev/tty}"
exec 3< "$TTY_IN"   # open the terminal (or test answers) once; every prompt reads from fd 3

cd "$(dirname "$0")/.."
mkdir -p logs
LOG="logs/unlock-guarded-$(date +%Y%m%d-%H%M%S).txt"
exec > >(tee "$LOG") 2>&1

CHECK_ONLY=0
[ "${1:-}" = "--check" ] && CHECK_ONLY=1

die() { echo; echo "ABORT: $*"; exit 1; }

ask() {  # $1 = exact command, $2 = what it changes
  echo
  echo ">>> About to run (WRITES to the clock): $1"
  echo "    Changes: $2"
  read -r -u 3 -p "    Type exactly 'yes' to run it (anything else aborts): " ans
  [ "$ans" = "yes" ] || die "not confirmed, nothing further sent"
}

echo "== guarded unlock $(date -u +%FT%TZ)  (log: $LOG)"
[ "$CHECK_ONLY" = 1 ] && echo "== --check mode: read-only"

# ---- pre-flight (read-only) ------------------------------------------------
command -v fastboot >/dev/null 2>&1 || die "fastboot not in PATH"
command -v python3  >/dev/null 2>&1 || die "python3 not found"
[ -f "$UNLOCK_PY" ] || die "missing $UNLOCK_PY"
[ -f "$CREDS" ]     || die "missing $CREDS"
got=$(sha256sum "$CREDS" | awk '{print $1}')
[ "$got" = "$EXPECT_SHA" ] || die "credentials zip hash mismatch: got $got"
echo "credentials zip hash OK"

if [ "${SKIP_CRED_LOAD:-0}" != 1 ]; then
  ( cd "$(dirname "$UNLOCK_PY")" && python3 -W ignore - "$CREDS" <<'EOF'
import sys
import at_auth_unlock as a
a.UnlockCredentials.from_credential_archive(sys.argv[1])
print("credentials load OK (local dry run)")
EOF
  ) || die "script could not load the credentials under this Python; nothing sent to the clock"
fi

devs=$(timeout 15 fastboot devices 2>&1 | grep -w fastboot || true)
n=$(printf '%s\n' "$devs" | grep -c . || true)
[ "$n" = 1 ] || die "need exactly ONE device in fastboot, found $n. Put the clock in fastboot first (Vol+ while adding power)."
SERIAL=$(printf '%s\n' "$devs" | awk '{print $1}')
echo "fastboot device found (note: -v output later prints the serial; do not share this log)"
fb() { fastboot -s "$SERIAL" "$@" 2>&1; }

echo; echo "-- read-only state"
for v in current-slot slot-successful:a slot-successful:b slot-retry-count:a slot-retry-count:b unlocked at-vboot-state; do
  echo "getvar $v: $(fb getvar "$v" | tr '\n' ' ')"
done
state=$(fb getvar at-vboot-state)
if echo "$state" | grep -Eq 'avb-locked(:\s*|=)0'; then
  die "device already reports AVB unlocked; nothing to do"
fi

if [ "$CHECK_ONLY" = 1 ]; then
  echo; echo "== --check finished: nothing was written. Save this log."
  exit 0
fi

echo
echo "NOTE: make sure dumps/rpmb.bin exists and is verified (mtk da rpmb r needs its own yes). Relock does not"
echo "provably restore state held there or the avb-min-versions rollback indexes."
read -r -u 3 -p "Type exactly 'continue' to go on: " c
[ "$c" = "continue" ] || die "stopped before any write"

# ---- write steps, each confirmed ---------------------------------------------
ask "python3 $UNLOCK_PY -s <serial> -v --clear_factory_digest=false $CREDS" \
    "sends 'oem at-get-vboot-unlock-challenge', 'get_staged', 'stage', then 'oem at-unlock-vboot' (persistent AVB lock state -> unlocked), then 'getvar at-vboot-state'. Undo: fastboot oem at-lock-vboot!"
python3 -W ignore "$UNLOCK_PY" -s "$SERIAL" -v --clear_factory_digest=false "$CREDS"
rc=$?
echo; echo "unlock script exit code: $rc"
echo "getvar at-vboot-state: $(fb getvar at-vboot-state | tr '\n' ' ')"
if [ "$rc" != 0 ]; then
  echo "The script reported failure. Check the state line above."
  echo "If it says avb-locked 0 (unlocked) while current-slot is still b, re-run this script is NOT needed:"
  echo "paste this log to Claude; the next step would be 'fastboot set_active a' only with your yes."
  die "unlock script failed; no further steps run"
fi

ask "fastboot -s <serial> set_active a" \
    "changes the active boot slot from b to a (unlocked devices are meant to run slot a). Undo: fastboot set_active b"
fb set_active a
echo "current-slot now: $(fb getvar current-slot | tr '\n' ' ')"

ask "fastboot -s <serial> reboot" \
    "reboots the clock into slot a, AVB unlocked. ThingsAdbEnabler should enable ADB at boot; setup screen may not complete."
fb reboot

echo
echo "== done. Now run:  lsusb | grep -i -E '0e8d|18d1|0bb4' ; adb devices   (paste the output)"
echo "== To relock: fastboot oem at-lock-vboot!  then  fastboot set_active b  then  fastboot reboot"
