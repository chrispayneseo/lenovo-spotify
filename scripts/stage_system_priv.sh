#!/usr/bin/env bash
# Stage a system_a copy that carries the Clock Display app as a PRIVILEGED system app, so it can install its own updates:
#   /system/priv-app/ClockDisplay/ClockDisplay.apk   (apps/clock/build/clock.apk)
#   /system/etc/permissions/privapp-permissions-clockdisplay.xml  (INSTALL_PACKAGES, DELETE_PACKAGES whitelist)
# NO device access. Source image: the current system_a (update_engine already disabled), default ~/work/stage_sys/system_a.noupdate.bin
# Output: $STAGE/system_a.priv.bin   (default STAGE=~/work/stage_priv)
#   bash scripts/stage_system_priv.sh
set -euo pipefail
export PAGER=cat
cd "$(dirname "$0")/.."
STAGE="${STAGE:-$HOME/work/stage_priv}"
SYS_SRC="${SYS_SRC:-$HOME/work/stage_sys/system_a.noupdate.bin}"
APK="${APK:-apps/clock/build/clock.apk}"
EXPECT_SRC_SHA="${EXPECT_SRC_SHA:-2663b1a30b2d02fb3e99f4eae2863c365e13f3db03cf874215137d0aadee753b}"
E2FSCK="${E2FSCK:-e2fsck}"
PKGDIR=/system/priv-app/ClockDisplay
XMLP=/system/etc/permissions/privapp-permissions-clockdisplay.xml
norm_fsck() { { grep -v -E '^e2fsck |^Pass [0-9]|^$|^[^ ]*: [0-9]+/[0-9]+ files' "$1" || true; } | sort; }
die() { echo "ABORT: $*"; exit 1; }
for t in debugfs e2fsck python3 sha256sum; do command -v "$t" >/dev/null || die "missing $t"; done
[ -f "$SYS_SRC" ] || die "missing $SYS_SRC"
[ -f "$APK" ] || die "missing $APK (build it with apps/clock/build.sh)"
mkdir -p "$STAGE"

echo "== inputs"; sha256sum "$SYS_SRC" "$APK"
got=$(sha256sum "$SYS_SRC" | awk '{print $1}')
[ "$got" = "$EXPECT_SRC_SHA" ] || [ "${SKIP_SRC_CHECK:-0}" = 1 ] || die "source image is not the known system_a with update_engine disabled (got $got)"
IMG="$STAGE/system_a.priv.bin"; cp "$SYS_SRC" "$IMG"

echo "-- baseline fsck (read-only)"
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-before.txt" 2>&1; BASE_RC=$?; set -e
norm_fsck "$STAGE/fsck-before.txt" > "$STAGE/fsck-before.norm"
if [ "$BASE_RC" = 0 ]; then echo clean; else
  echo "baseline fsck exit $BASE_RC, pre-existing warnings (we only require that the edit adds none):"; cat "$STAGE/fsck-before.norm"
  [ "$BASE_RC" -le 4 ] || die "baseline fsck failed badly; not touching it"; fi

echo "-- reference entries (to copy owner, mode and SELinux labels)"
debugfs -R "ls -p /system/priv-app" "$IMG" 2>/dev/null | awk -F/ '$6!="" && $6!="." && $6!=".." {print $6}' > "$STAGE/privapps.txt"
head -8 "$STAGE/privapps.txt"; [ -s "$STAGE/privapps.txt" ] || die "/system/priv-app has no entries to copy labels from"
REFDIR=/system/priv-app/$(head -1 "$STAGE/privapps.txt")
REFAPK=$(debugfs -R "ls -p $REFDIR" "$IMG" 2>/dev/null | awk -F/ '$6 ~ /\.apk$/ {print $6; exit}')
[ -n "$REFAPK" ] || die "no .apk found in $REFDIR to copy the file label from"
REFXML=/system/etc/permissions/platform.xml
exists() { debugfs -R "stat $1" "$IMG" 2>&1 | grep -q '^Inode:'; }     # debugfs exits 0 even for missing paths
exists "$REFXML" || die "$REFXML not found"
for pair in "$REFDIR:$STAGE/label.dir" "$REFDIR/$REFAPK:$STAGE/label.apk" "$REFXML:$STAGE/label.xml"; do
  src=${pair%%:*}; dst=${pair##*:}
  debugfs -R "ea_get -f $dst $src security.selinux" "$IMG" >/dev/null 2>&1 || die "cannot read the SELinux label of $src"
  echo "label of $src: $(tr -d '\0' < "$dst")"
done
! exists "$PKGDIR" || die "$PKGDIR already exists in the image"
! exists "$XMLP" || die "$XMLP already exists in the image"

# native libraries of the app (librespot, Vosk, JNA) must be pre-extracted next to the APK for a system app: <app dir>/lib/arm/*.so
LIBDIR=$PKGDIR/lib/arm
rm -rf "$STAGE/libs" && mkdir -p "$STAGE/libs"
unzip -q -o "$APK" 'lib/armeabi-v7a/*.so' -d "$STAGE/libs" 2>/dev/null || true
LIBS=$(ls "$STAGE/libs/lib/armeabi-v7a/" 2>/dev/null || true)
echo "-- native libraries from the APK: ${LIBS:-none}"
cat > "$STAGE/privapp.xml" <<'X'
<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.chris.hello">
        <permission name="android.permission.INSTALL_PACKAGES"/>
        <permission name="android.permission.DELETE_PACKAGES"/>
    </privapp-permissions>
</permissions>
X
{ cat <<CMDS
mkdir $PKGDIR
sif $PKGDIR mode 040755
sif $PKGDIR uid 0
sif $PKGDIR gid 0
ea_set -f $STAGE/label.dir $PKGDIR security.selinux
cd $PKGDIR
write $APK ClockDisplay.apk
sif $PKGDIR/ClockDisplay.apk mode 0100644
sif $PKGDIR/ClockDisplay.apk uid 0
sif $PKGDIR/ClockDisplay.apk gid 0
ea_set -f $STAGE/label.apk $PKGDIR/ClockDisplay.apk security.selinux
CMDS
if [ -n "$LIBS" ]; then
  echo "mkdir $PKGDIR/lib"; echo "sif $PKGDIR/lib mode 040755"; echo "sif $PKGDIR/lib uid 0"; echo "sif $PKGDIR/lib gid 0"; echo "ea_set -f $STAGE/label.dir $PKGDIR/lib security.selinux"
  echo "mkdir $LIBDIR"; echo "sif $LIBDIR mode 040755"; echo "sif $LIBDIR uid 0"; echo "sif $LIBDIR gid 0"; echo "ea_set -f $STAGE/label.dir $LIBDIR security.selinux"
  echo "cd $LIBDIR"
  for f in $LIBS; do
    echo "write $STAGE/libs/lib/armeabi-v7a/$f $f"
    echo "sif $LIBDIR/$f mode 0100755"; echo "sif $LIBDIR/$f uid 0"; echo "sif $LIBDIR/$f gid 0"
    echo "ea_set -f $STAGE/label.apk $LIBDIR/$f security.selinux"
  done
fi
cat <<CMDS
cd /system/etc/permissions
write $STAGE/privapp.xml privapp-permissions-clockdisplay.xml
sif $XMLP mode 0100644
sif $XMLP uid 0
sif $XMLP gid 0
ea_set -f $STAGE/label.xml $XMLP security.selinux
CMDS
} > "$STAGE/debugfs.cmds"
debugfs -w -f "$STAGE/debugfs.cmds" "$IMG" >"$STAGE/debugfs-out.txt" 2>&1 || { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs failed (out of space?)"; }
grep -qi "no space\|error" "$STAGE/debugfs-out.txt" && { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs reported a problem"; } || true

echo "-- verify"
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-after.txt" 2>&1; AFTER_RC=$?; set -e
norm_fsck "$STAGE/fsck-after.txt" > "$STAGE/fsck-after.norm"
NEW=$(comm -13 "$STAGE/fsck-before.norm" "$STAGE/fsck-after.norm")
if [ -n "$NEW" ] || [ "$AFTER_RC" -gt "$BASE_RC" ]; then echo "NEW fsck problems:"; echo "$NEW"; tail -15 "$STAGE/fsck-after.txt"; die "fsck got worse (exit $BASE_RC -> $AFTER_RC)"; fi
echo "fsck after: no new problems (exit $BASE_RC -> $AFTER_RC)"
debugfs -R "ls -l $PKGDIR" "$IMG" 2>/dev/null
debugfs -R "ls -l /system/etc/permissions" "$IMG" 2>/dev/null | grep clockdisplay
for pair in "$PKGDIR:$STAGE/label.dir" "$PKGDIR/ClockDisplay.apk:$STAGE/label.apk" "$XMLP:$STAGE/label.xml"; do
  f=${pair%%:*}; l=${pair##*:}
  debugfs -R "ea_get -f $STAGE/label.chk $f security.selinux" "$IMG" >/dev/null 2>&1
  cmp -s "$l" "$STAGE/label.chk" || die "label of $f is wrong"
  echo "label ok: $f = $(tr -d '\0' < "$STAGE/label.chk")"
done
debugfs -R "dump $PKGDIR/ClockDisplay.apk $STAGE/apk.readback" "$IMG" >/dev/null 2>&1
a=$(sha256sum "$APK" | awk '{print $1}'); b=$(sha256sum "$STAGE/apk.readback" | awk '{print $1}')
[ "$a" = "$b" ] || die "APK inside the image differs from the source"; echo "APK inside the image matches the source ($a)"
for f in $LIBS; do
  debugfs -R "dump $LIBDIR/$f $STAGE/lib.readback" "$IMG" >/dev/null 2>&1
  [ "$(sha256sum < "$STAGE/libs/lib/armeabi-v7a/$f")" = "$(sha256sum < "$STAGE/lib.readback")" ] || die "$f inside the image differs from the APK's copy"
  debugfs -R "stat $LIBDIR/$f" "$IMG" 2>/dev/null | grep -qE "Mode: +0755" || die "$f is not mode 0755 in the image"
  echo "lib ok: $f ($(stat -c %s "$STAGE/libs/lib/armeabi-v7a/$f") bytes, 0755)"
done
debugfs -R "dump $XMLP $STAGE/xml.readback" "$IMG" >/dev/null 2>&1
cmp -s "$STAGE/privapp.xml" "$STAGE/xml.readback" || die "permissions XML inside the image differs"; echo "permissions XML inside the image matches"
[ "$(stat -c %s "$IMG")" = "$(stat -c %s "$SYS_SRC")" ] || die "image size changed"
echo "image size unchanged: $(stat -c %s "$IMG") bytes"
echo; echo "== staged"; sha256sum "$IMG"
echo "== done. Nothing was written to the clock."
