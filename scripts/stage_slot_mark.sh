#!/usr/bin/env bash
# Stage a system_a copy that marks the running A/B slot "successful" on every boot (NO device access).
# Why: with update_engine disabled (our edit) nothing ever marks slot A successful, so the bootloader counts its boot tries
# down to 0, marks slot A unbootable and falls back to the stock slot B (seen 2026-10-07: current-slot b, slot-unbootable a=yes).
# Stock Android's update_engine marks the boot successful shortly after it starts (about 45 s). We keep update_engine.rc as it is
# ("disabled") and ADD one rc file that starts it after boot_completed and stops it again after 150 s, so it is not running
# for long (it only applies OTA payloads when some app hands it one).
#   /system/etc/init/clock-slot.rc
# Source: the system_a image currently on the clock (default ~/work/stage_two/system_a.two.bin, sha b691f10f...f4a0).
# Output: $STAGE/system_a.slot.bin   (default STAGE=~/work/stage_slot)
set -euo pipefail
export PAGER=cat
cd "$(dirname "$0")/.."
STAGE="${STAGE:-$HOME/work/stage_slot}"
SYS_SRC="${SYS_SRC:-$HOME/work/stage_two/system_a.two.bin}"
EXPECT_SRC_SHA="${EXPECT_SRC_SHA:-b691f10f03d88d50a8abfbc67993429bd1d801a271b755533760c0dc2d95f4a0}"
E2FSCK="${E2FSCK:-e2fsck}"
RC=/system/etc/init/clock-slot.rc
norm_fsck() { { grep -v -E '^e2fsck |^Pass [0-9]|^$|^[^ ]*: [0-9]+/[0-9]+ files' "$1" || true; } | sort; }
die() { echo "ABORT: $*"; exit 1; }
for t in debugfs e2fsck sha256sum; do command -v "$t" >/dev/null || die "missing $t"; done
[ -f "$SYS_SRC" ] || die "missing $SYS_SRC"
mkdir -p "$STAGE"
echo "== input"; sha256sum "$SYS_SRC"
got=$(sha256sum "$SYS_SRC" | awk '{print $1}')
[ "$got" = "$EXPECT_SRC_SHA" ] || [ "${SKIP_SRC_CHECK:-0}" = 1 ] || die "source is not the system_a image on the clock (got $got)"
IMG="$STAGE/system_a.slot.bin"; cp "$SYS_SRC" "$IMG"
exists() { debugfs -R "stat $1" "$IMG" 2>&1 | grep -q '^Inode:'; }
! exists "$RC" || die "$RC already exists in the source image"
exists /system/etc/init/update_engine.rc || die "update_engine.rc not found"
debugfs -R "cat /system/etc/init/update_engine.rc" "$IMG" 2>/dev/null | grep -q '^ *disabled' || die "update_engine.rc is not disabled in the source (this script expects our edited image)"

echo "-- baseline fsck (read-only)"
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-before.txt" 2>&1; BASE_RC=$?; set -e
norm_fsck "$STAGE/fsck-before.txt" > "$STAGE/fsck-before.norm"
if [ "$BASE_RC" = 0 ]; then echo clean; else echo "baseline fsck exit $BASE_RC:"; cat "$STAGE/fsck-before.norm"; [ "$BASE_RC" -le 4 ] || die "baseline fsck failed badly"; fi

# copy owner, mode and SELinux label from the neighbouring clock-adb.rc (an rc file we added the same way) or update_engine.rc
REF=/system/etc/init/update_engine.rc
debugfs -R "ea_get -f $STAGE/label.rc $REF security.selinux" "$IMG" >/dev/null 2>&1 || die "cannot read the label of $REF"
echo "label of $REF: $(tr -d '\0' < "$STAGE/label.rc")"
cat > "$STAGE/clock-slot.rc" <<'X'
# Clock project: mark the running slot successful so the bootloader does not fall back to slot B.
# update_engine marks the boot successful ~45 s after it starts; stop it again after 150 s.
on property:sys.boot_completed=1
    start update_engine
    start clock_ue_timer

service clock_ue_timer /system/bin/sh -c "sleep 150"
    disabled
    oneshot
    user shell
    group shell
    seclabel u:r:shell:s0

on property:init.svc.clock_ue_timer=stopped
    stop update_engine
X
{
  echo "cd /system/etc/init"
  echo "write $STAGE/clock-slot.rc clock-slot.rc"
  echo "sif $RC mode 0100644"; echo "sif $RC uid 0"; echo "sif $RC gid 0"
  echo "ea_set -f $STAGE/label.rc $RC security.selinux"
} > "$STAGE/debugfs.cmds"
debugfs -w -f "$STAGE/debugfs.cmds" "$IMG" >"$STAGE/debugfs-out.txt" 2>&1 || { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs failed"; }
grep -qi "no space\|error" "$STAGE/debugfs-out.txt" && { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs reported a problem"; } || true

echo "-- verify"
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-after.txt" 2>&1; AFTER_RC=$?; set -e
norm_fsck "$STAGE/fsck-after.txt" > "$STAGE/fsck-after.norm"
NEW=$(comm -13 "$STAGE/fsck-before.norm" "$STAGE/fsck-after.norm")
if [ -n "$NEW" ] || [ "$AFTER_RC" -gt "$BASE_RC" ]; then echo "NEW fsck problems:"; echo "$NEW"; tail -15 "$STAGE/fsck-after.txt"; die "fsck got worse (exit $BASE_RC -> $AFTER_RC)"; fi
echo "fsck after: no new problems (exit $BASE_RC -> $AFTER_RC)"
debugfs -R "ea_get -f $STAGE/label.chk $RC security.selinux" "$IMG" >/dev/null 2>&1
cmp -s "$STAGE/label.rc" "$STAGE/label.chk" || die "label of $RC is wrong"; echo "label ok: $(tr -d '\0' < "$STAGE/label.chk")"
debugfs -R "stat $RC" "$IMG" 2>/dev/null | grep -qE "Mode: +0644" || die "$RC is not mode 0644"
debugfs -R "dump $RC $STAGE/readback" "$IMG" >/dev/null 2>&1
[ "$(sha256sum < "$STAGE/clock-slot.rc")" = "$(sha256sum < "$STAGE/readback")" ] || die "rc inside the image differs from the source"
echo "rc inside the image matches the source"
# nothing else may differ: compare the file tree of source and output (names, sizes) outside the new file and directory timestamps
for i in "$SYS_SRC" "$IMG"; do debugfs -R "ls -p /system/etc/init" "$i" 2>/dev/null | awk -F/ '$6!="" {print $6, $7}' | grep -v clock-slot | sort > "$STAGE/init.$(basename "$i").lst"; done
cmp -s "$STAGE/init.$(basename "$SYS_SRC").lst" "$STAGE/init.$(basename "$IMG").lst" || die "other files in /system/etc/init changed"
[ "$(stat -c %s "$IMG")" = "$(stat -c %s "$SYS_SRC")" ] || die "image size changed"
echo "image size unchanged: $(stat -c %s "$IMG") bytes"
echo; echo "== staged"; sha256sum "$IMG"
echo "== done. Nothing was written to the clock."
