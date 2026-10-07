#!/usr/bin/env bash
# Stage a system_a copy with the NEW privileged updater APK (NO device access).
# Why: com.chris.updater v1 defines the signature permission com.chris.updater.CONTROL but never requested it, so it does not hold it
# (the clock app works around that since v20). v2 adds the <uses-permission>. Only the APK file /system/priv-app/ClockUpdater/ClockUpdater.apk
# is replaced; owner, mode and SELinux label are kept. Everything else in the image stays as it is.
# Source: the system_a image currently on the clock (with clock-slot.rc): ~/work/stage_slot/system_a.slot.bin, sha 5850a50f...2fadf.
# Input: apps/updater/build/updater.apk, built on the Dell with `bash apps/updater/build.sh` (it bakes the public key + update URL).
# Output: $STAGE/system_a.updfix.bin   (default STAGE=~/work/stage_updfix)
set -euo pipefail
export PAGER=cat
cd "$(dirname "$0")/.."
STAGE="${STAGE:-$HOME/work/stage_updfix}"
SYS_SRC="${SYS_SRC:-$HOME/work/stage_slot/system_a.slot.bin}"
EXPECT_SRC_SHA="${EXPECT_SRC_SHA:-5850a50f9617f2fbc8857e596a98b796ae78af85b3e5e08d9d7b29403bd2fadf}"
UPD_APK="${UPD_APK:-apps/updater/build/updater.apk}"
E2FSCK="${E2FSCK:-e2fsck}"
BT=/usr/lib/android-sdk/build-tools/debian
DST=/system/priv-app/ClockUpdater/ClockUpdater.apk
norm_fsck() { { grep -v -E '^e2fsck |^Pass [0-9]|^$|^[^ ]*: [0-9]+/[0-9]+ files' "$1" || true; } | sort; }
die() { echo "ABORT: $*"; exit 1; }
for t in debugfs e2fsck sha256sum; do command -v "$t" >/dev/null || die "missing $t"; done
[ -f "$SYS_SRC" ] || die "missing $SYS_SRC"
[ -f "$UPD_APK" ] || die "missing $UPD_APK (run: bash apps/updater/build.sh)"
mkdir -p "$STAGE"
echo "== inputs"; sha256sum "$SYS_SRC" "$UPD_APK"
got=$(sha256sum "$SYS_SRC" | awk '{print $1}')
[ "$got" = "$EXPECT_SRC_SHA" ] || [ "${SKIP_SRC_CHECK:-0}" = 1 ] || die "source is not the system_a image on the clock (got $got)"
if [ -x "$BT/aapt" ]; then
  B=$("$BT/aapt" dump badging "$UPD_APK"); echo "$B" | head -1
  case "$B" in *"package: name='com.chris.updater'"*) ;; *) die "$UPD_APK is not com.chris.updater";; esac
  PERMS=$("$BT/aapt" dump permissions "$UPD_APK")
  case "$PERMS" in *"uses-permission: name='com.chris.updater.CONTROL'"*) ;; *) die "the new APK does not request com.chris.updater.CONTROL (stale build?)";; esac
  VC=$(echo "$B" | sed -n "s/.*versionCode='\([0-9]*\)'.*/\1/p" | head -1)
  [ "${VC:-0}" -ge 2 ] || die "updater versionCode must be 2 or higher (got ${VC:-none})"
  ZL=$(unzip -l "$UPD_APK")        # into a variable: "grep -q" on a pipe would make unzip die of SIGPIPE under pipefail
  case "$ZL" in *assets/update_url*) ;; *) die "the APK lacks the update URL (build it on the Dell)";; esac
  case "$ZL" in *assets/update_pub.der*) ;; *) die "the APK lacks the update public key (build it on the Dell)";; esac
  echo "new APK requests CONTROL; versionCode ok; update URL + public key bundled"
fi
IMG="$STAGE/system_a.updfix.bin"; cp "$SYS_SRC" "$IMG"
exists() { debugfs -R "stat $1" "$IMG" 2>&1 | grep -q '^Inode:'; }
exists "$DST" || die "$DST not found in the source image"
exists /system/etc/init/clock-slot.rc || die "clock-slot.rc missing in the source image (wrong source?)"

echo "-- baseline fsck (read-only)"
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-before.txt" 2>&1; BASE_RC=$?; set -e
norm_fsck "$STAGE/fsck-before.txt" > "$STAGE/fsck-before.norm"
if [ "$BASE_RC" = 0 ]; then echo clean; else echo "baseline fsck exit $BASE_RC:"; cat "$STAGE/fsck-before.norm"; [ "$BASE_RC" -le 4 ] || die "baseline fsck failed badly"; fi

debugfs -R "ea_get -f $STAGE/label.old $DST security.selinux" "$IMG" >/dev/null 2>&1 || die "cannot read the label of $DST"
echo "label of the current updater APK: $(tr -d '\0' < "$STAGE/label.old")"
debugfs -R "dump /system/etc/init/clock-slot.rc $STAGE/slot.before" "$IMG" >/dev/null 2>&1
debugfs -R "dump /system/app/ClockDisplay/ClockDisplay.apk $STAGE/clock.before" "$IMG" >/dev/null 2>&1 || true
{
  echo "cd /system/priv-app/ClockUpdater"
  echo "rm ClockUpdater.apk"
  echo "write $UPD_APK ClockUpdater.apk"
  echo "sif $DST mode 0100644"; echo "sif $DST uid 0"; echo "sif $DST gid 0"
  echo "ea_set -f $STAGE/label.old $DST security.selinux"
} > "$STAGE/debugfs.cmds"
debugfs -w -f "$STAGE/debugfs.cmds" "$IMG" >"$STAGE/debugfs-out.txt" 2>&1 || { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs failed"; }
grep -qi "no space\|error" "$STAGE/debugfs-out.txt" && { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs reported a problem"; } || true

echo "-- verify"
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-after.txt" 2>&1; AFTER_RC=$?; set -e
norm_fsck "$STAGE/fsck-after.txt" > "$STAGE/fsck-after.norm"
NEW=$(comm -13 "$STAGE/fsck-before.norm" "$STAGE/fsck-after.norm")
if [ -n "$NEW" ] || [ "$AFTER_RC" -gt "$BASE_RC" ]; then echo "NEW fsck problems:"; echo "$NEW"; tail -15 "$STAGE/fsck-after.txt"; die "fsck got worse (exit $BASE_RC -> $AFTER_RC)"; fi
echo "fsck after: no new problems (exit $BASE_RC -> $AFTER_RC)"
debugfs -R "ea_get -f $STAGE/label.chk $DST security.selinux" "$IMG" >/dev/null 2>&1
cmp -s "$STAGE/label.old" "$STAGE/label.chk" || die "label of $DST changed"; echo "label unchanged: $(tr -d '\0' < "$STAGE/label.chk")"
debugfs -R "stat $DST" "$IMG" 2>/dev/null | grep -qE "Mode: +0644" || die "$DST is not mode 0644"
debugfs -R "dump $DST $STAGE/readback" "$IMG" >/dev/null 2>&1
[ "$(sha256sum < "$UPD_APK")" = "$(sha256sum < "$STAGE/readback")" ] || die "the APK inside the image differs from the source"
echo "updater APK inside the image matches the source"
debugfs -R "dump /system/etc/init/clock-slot.rc $STAGE/slot.after" "$IMG" >/dev/null 2>&1
cmp -s "$STAGE/slot.before" "$STAGE/slot.after" || die "clock-slot.rc changed"
if [ -s "$STAGE/clock.before" ]; then
  debugfs -R "dump /system/app/ClockDisplay/ClockDisplay.apk $STAGE/clock.after" "$IMG" >/dev/null 2>&1
  cmp -s "$STAGE/clock.before" "$STAGE/clock.after" || die "the clock APK in the image changed"
fi
echo "clock-slot.rc and the clock APK in the image are unchanged"
[ "$(stat -c %s "$IMG")" = "$(stat -c %s "$SYS_SRC")" ] || die "image size changed"
echo "image size unchanged: $(stat -c %s "$IMG") bytes"
echo; echo "== staged"; sha256sum "$IMG"
echo "== done. Nothing was written to the clock."
