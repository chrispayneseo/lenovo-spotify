#!/usr/bin/env bash
# Stage a system_a copy with the TWO-PACKAGE self-update design (NO device access):
#   /system/app/ClockDisplay/ClockDisplay.apk (+ lib/arm/*.so)     the clock app, a NORMAL system app (apps/clock/build/clock.apk)
#   /system/priv-app/ClockUpdater/ClockUpdater.apk                  the privileged, never-updated installer (apps/updater/build/updater.apk)
#   /system/etc/permissions/privapp-permissions-clockupdater.xml    INSTALL_PACKAGES / DELETE_PACKAGES whitelist for com.chris.updater
# Why: a privileged app that gets a /data update loses its privilege at the next reboot (seen 2026-10-01), so the installer lives in a
# package that is never updated, and the clock app needs no privilege at all.
# Source image: system_a with update_engine disabled and NO ClockDisplay in it (default ~/work/stage_sys/system_a.noupdate.bin).
# Output: $STAGE/system_a.two.bin   (default STAGE=~/work/stage_two)
set -euo pipefail
export PAGER=cat
cd "$(dirname "$0")/.."
STAGE="${STAGE:-$HOME/work/stage_two}"
SYS_SRC="${SYS_SRC:-$HOME/work/stage_sys/system_a.noupdate.bin}"
CLOCK_APK="${CLOCK_APK:-apps/clock/build/clock.apk}"
UPD_APK="${UPD_APK:-apps/updater/build/updater.apk}"
EXPECT_SRC_SHA="${EXPECT_SRC_SHA:-2663b1a30b2d02fb3e99f4eae2863c365e13f3db03cf874215137d0aadee753b}"
E2FSCK="${E2FSCK:-e2fsck}"
CDIR=/system/app/ClockDisplay
UDIR=/system/priv-app/ClockUpdater
XMLP=/system/etc/permissions/privapp-permissions-clockupdater.xml
norm_fsck() { { grep -v -E '^e2fsck |^Pass [0-9]|^$|^[^ ]*: [0-9]+/[0-9]+ files' "$1" || true; } | sort; }
die() { echo "ABORT: $*"; exit 1; }
for t in debugfs e2fsck python3 sha256sum unzip; do command -v "$t" >/dev/null || die "missing $t"; done
[ -f "$SYS_SRC" ] || die "missing $SYS_SRC"
[ -f "$CLOCK_APK" ] || die "missing $CLOCK_APK (apps/clock/build.sh)"
[ -f "$UPD_APK" ] || die "missing $UPD_APK (apps/updater/build.sh)"
mkdir -p "$STAGE"

echo "== inputs"; sha256sum "$SYS_SRC" "$CLOCK_APK" "$UPD_APK"
got=$(sha256sum "$SYS_SRC" | awk '{print $1}')
[ "$got" = "$EXPECT_SRC_SHA" ] || [ "${SKIP_SRC_CHECK:-0}" = 1 ] || die "source image is not the known system_a with update_engine disabled (got $got)"
IMG="$STAGE/system_a.two.bin"; cp "$SYS_SRC" "$IMG"
exists() { debugfs -R "stat $1" "$IMG" 2>&1 | grep -q '^Inode:'; }     # debugfs exits 0 even for missing paths

echo "-- baseline fsck (read-only)"
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-before.txt" 2>&1; BASE_RC=$?; set -e
norm_fsck "$STAGE/fsck-before.txt" > "$STAGE/fsck-before.norm"
if [ "$BASE_RC" = 0 ]; then echo clean; else
  echo "baseline fsck exit $BASE_RC, pre-existing warnings (we only require that the edit adds none):"; cat "$STAGE/fsck-before.norm"
  [ "$BASE_RC" -le 4 ] || die "baseline fsck failed badly; not touching it"; fi

# reference entries: a normal /system/app app and a /system/priv-app app, to copy owner, mode and SELinux labels from
refapp() {  # $1 = parent dir, $2 = tag
  debugfs -R "ls -p $1" "$IMG" 2>/dev/null | awk -F/ '$6!="" && $6!="." && $6!=".." {print $6}' > "$STAGE/refs.$2"
  [ -s "$STAGE/refs.$2" ] || die "$1 has no entries to copy labels from"
  local d="$1/$(head -1 "$STAGE/refs.$2")"
  local a; a=$(debugfs -R "ls -p $d" "$IMG" 2>/dev/null | awk -F/ '$6 ~ /\.apk$/ {print $6; exit}')
  [ -n "$a" ] || die "no .apk found in $d"
  for pair in "$d:$STAGE/label.$2.dir" "$d/$a:$STAGE/label.$2.apk"; do
    src=${pair%%:*}; dst=${pair##*:}
    debugfs -R "ea_get -f $dst $src security.selinux" "$IMG" >/dev/null 2>&1 || die "cannot read the SELinux label of $src"
    echo "label of $src: $(tr -d '\0' < "$dst")"
  done
}
echo "-- reference entries"; refapp /system/app app; refapp /system/priv-app priv
REFXML=/system/etc/permissions/platform.xml
exists "$REFXML" || die "$REFXML not found"
debugfs -R "ea_get -f $STAGE/label.xml $REFXML security.selinux" "$IMG" >/dev/null 2>&1 || die "cannot read the label of $REFXML"
for x in "$CDIR" "$UDIR" "$XMLP" /system/priv-app/ClockDisplay /system/etc/permissions/privapp-permissions-clockdisplay.xml; do ! exists "$x" || die "$x already exists in the source image"; done

# the clock app's native libraries (librespot, Vosk, JNA) must sit next to the APK for a system app: <app dir>/lib/arm/*.so
LIBDIR=$CDIR/lib/arm
rm -rf "$STAGE/libs" && mkdir -p "$STAGE/libs"
unzip -q -o "$CLOCK_APK" 'lib/armeabi-v7a/*.so' -d "$STAGE/libs" 2>/dev/null || true
LIBS=$(ls "$STAGE/libs/lib/armeabi-v7a/" 2>/dev/null || true)
echo "-- native libraries from the clock APK: ${LIBS:-none}"
cat > "$STAGE/privapp.xml" <<'X'
<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.chris.updater">
        <permission name="android.permission.INSTALL_PACKAGES"/>
        <permission name="android.permission.DELETE_PACKAGES"/>
    </privapp-permissions>
</permissions>
X
mkd() { echo "mkdir $1"; echo "sif $1 mode 040755"; echo "sif $1 uid 0"; echo "sif $1 gid 0"; echo "ea_set -f $2 $1 security.selinux"; }
mkf() { echo "write $1 $(basename "$2")"; echo "sif $2 mode ${4:-0100644}"; echo "sif $2 uid 0"; echo "sif $2 gid 0"; echo "ea_set -f $3 $2 security.selinux"; }
{
  mkd "$CDIR" "$STAGE/label.app.dir"
  echo "cd $CDIR"; mkf "$CLOCK_APK" "$CDIR/ClockDisplay.apk" "$STAGE/label.app.apk"
  if [ -n "$LIBS" ]; then
    mkd "$CDIR/lib" "$STAGE/label.app.dir"; mkd "$LIBDIR" "$STAGE/label.app.dir"; echo "cd $LIBDIR"
    for f in $LIBS; do mkf "$STAGE/libs/lib/armeabi-v7a/$f" "$LIBDIR/$f" "$STAGE/label.app.apk" 0100755; done
  fi
  mkd "$UDIR" "$STAGE/label.priv.dir"
  echo "cd $UDIR"; mkf "$UPD_APK" "$UDIR/ClockUpdater.apk" "$STAGE/label.priv.apk"
  echo "cd /system/etc/permissions"; mkf "$STAGE/privapp.xml" "$XMLP" "$STAGE/label.xml" 0100644
} > "$STAGE/debugfs.cmds"
# mkf writes "write <src> <basename of dst>": fix the name for privapp.xml (its name differs from the source file)
sed -i "s#^write $STAGE/privapp.xml privapp.xml\$#write $STAGE/privapp.xml privapp-permissions-clockupdater.xml#" "$STAGE/debugfs.cmds"
grep -q "privapp-permissions-clockupdater.xml" "$STAGE/debugfs.cmds" || die "internal: permissions file name not set"
sed -i "s#^write $CLOCK_APK clock.apk\$#write $CLOCK_APK ClockDisplay.apk#; s#^write $UPD_APK updater.apk\$#write $UPD_APK ClockUpdater.apk#" "$STAGE/debugfs.cmds"
grep -q "ClockDisplay.apk$" "$STAGE/debugfs.cmds" && grep -q "ClockUpdater.apk$" "$STAGE/debugfs.cmds" || die "internal: apk names not set"
debugfs -w -f "$STAGE/debugfs.cmds" "$IMG" >"$STAGE/debugfs-out.txt" 2>&1 || { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs failed (out of space?)"; }
grep -qi "no space\|error" "$STAGE/debugfs-out.txt" && { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs reported a problem"; } || true

echo "-- verify"
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-after.txt" 2>&1; AFTER_RC=$?; set -e
norm_fsck "$STAGE/fsck-after.txt" > "$STAGE/fsck-after.norm"
NEW=$(comm -13 "$STAGE/fsck-before.norm" "$STAGE/fsck-after.norm")
if [ -n "$NEW" ] || [ "$AFTER_RC" -gt "$BASE_RC" ]; then echo "NEW fsck problems:"; echo "$NEW"; tail -15 "$STAGE/fsck-after.txt"; die "fsck got worse (exit $BASE_RC -> $AFTER_RC)"; fi
echo "fsck after: no new problems (exit $BASE_RC -> $AFTER_RC)"
for d in "$CDIR" "$UDIR"; do debugfs -R "ls -l $d" "$IMG" 2>/dev/null; done
debugfs -R "ls -l $LIBDIR" "$IMG" 2>/dev/null
debugfs -R "ls -l /system/etc/permissions" "$IMG" 2>/dev/null | grep clockupdater
chk_label() { # path label-file
  debugfs -R "ea_get -f $STAGE/label.chk $1 security.selinux" "$IMG" >/dev/null 2>&1
  cmp -s "$2" "$STAGE/label.chk" || die "label of $1 is wrong"; echo "label ok: $1 = $(tr -d '\0' < "$STAGE/label.chk")"; }
chk_label "$CDIR" "$STAGE/label.app.dir"; chk_label "$CDIR/ClockDisplay.apk" "$STAGE/label.app.apk"
chk_label "$UDIR" "$STAGE/label.priv.dir"; chk_label "$UDIR/ClockUpdater.apk" "$STAGE/label.priv.apk"
chk_label "$XMLP" "$STAGE/label.xml"
chk_same() { # image path, source file, what
  debugfs -R "dump $1 $STAGE/readback" "$IMG" >/dev/null 2>&1
  [ "$(sha256sum < "$2")" = "$(sha256sum < "$STAGE/readback")" ] || die "$3 inside the image differs from the source"; echo "$3 inside the image matches the source"; }
chk_same "$CDIR/ClockDisplay.apk" "$CLOCK_APK" "clock APK"
chk_same "$UDIR/ClockUpdater.apk" "$UPD_APK" "updater APK"
chk_same "$XMLP" "$STAGE/privapp.xml" "permissions XML"
for f in $LIBS; do
  chk_same "$LIBDIR/$f" "$STAGE/libs/lib/armeabi-v7a/$f" "lib $f"
  debugfs -R "stat $LIBDIR/$f" "$IMG" 2>/dev/null | grep -qE "Mode: +0755" || die "$f is not mode 0755 in the image"
done
exists /system/priv-app/ClockDisplay && die "unexpected old ClockDisplay priv-app in the image" || true
[ "$(stat -c %s "$IMG")" = "$(stat -c %s "$SYS_SRC")" ] || die "image size changed"
echo "image size unchanged: $(stat -c %s "$IMG") bytes"
echo; echo "== staged"; sha256sum "$IMG"
echo "== done. Nothing was written to the clock."
