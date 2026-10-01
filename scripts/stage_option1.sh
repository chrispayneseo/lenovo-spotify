#!/usr/bin/env bash
# Stage the two Option-1 images on the Dell. NO device access; dumps/ is only READ.
#   bash scripts/stage_option1.sh
# Produces (outside the repo, default ~/work/stage):
#   vbmeta_a.patched.bin  = dumps/partitions/vbmeta_a.bin with AVB header flags 0 -> 1 (HASHTREE_DISABLED)
#   oem_a.modified.bin    = dumps/partitions/oem_a.bin + /app/com.chris.hello/app.apk (root:root, 0755/0644, label oemfs)
# Needs: debugfs, e2fsck (e2fsprogs), python3. Nothing here is written to the clock.
set -euo pipefail
export PAGER=cat   # debugfs would otherwise open `less` and wait for a keypress
cd "$(dirname "$0")/.."

STAGE="${STAGE:-$HOME/work/stage}"
OEM_SRC="${OEM_SRC:-dumps/partitions/oem_a.bin}"
VBMETA_SRC="${VBMETA_SRC:-dumps/partitions/vbmeta_a.bin}"
APK="${APK:-apps/hello/dist/hello.apk}"
PKG=com.chris.hello
LABEL='u:object_r:oemfs:s0'
mkdir -p "$STAGE"

die() { echo "ABORT: $*"; exit 1; }
for t in debugfs e2fsck python3 sha256sum; do command -v "$t" >/dev/null || die "missing $t (sudo apt install e2fsprogs)"; done
for f in "$OEM_SRC" "$VBMETA_SRC" "$APK"; do [ -f "$f" ] || die "missing $f"; done

echo "== inputs"
sha256sum "$OEM_SRC" "$VBMETA_SRC" "$APK"
# inputs must equal the verified dump hashes (skipped for test overrides)
if [ "$OEM_SRC" = dumps/partitions/oem_a.bin ]; then
  ( cd dumps && grep -E ' \./partitions/(oem_a|vbmeta_a)\.bin$' ../dumps.sha256 | sha256sum -c - ) || die "dump hash mismatch"
fi

echo; echo "== 1/2 vbmeta_a patched copy (flags 0 -> 1)"
python3 scripts/patch_vbmeta_flags.py "$VBMETA_SRC" "$STAGE/vbmeta_a.patched.bin" 1

echo; echo "== 2/2 oem_a modified copy"
cp "$OEM_SRC" "$STAGE/oem_a.modified.bin"
IMG="$STAGE/oem_a.modified.bin"

echo "-- baseline fsck of the unmodified copy (read-only)"
e2fsck -fn "$IMG" >"$STAGE/fsck-before.txt" 2>&1 && echo "clean" || { cat "$STAGE/fsck-before.txt"; die "baseline filesystem is not clean; not touching it"; }

echo "-- existing siblings (for comparison)"
debugfs -R "ls -l /app" "$IMG" 2>/dev/null | head -12
SIB=$(debugfs -R "ls -p /app" "$IMG" 2>/dev/null | awk -F/ '$6 != "" && $6 != "." && $6 != ".." {print $6; exit}')
[ -n "$SIB" ] || die "could not find a sibling app directory under /app"
echo "sibling used for reference: $SIB"
debugfs -R "stat /app/$SIB" "$IMG" 2>/dev/null | grep -E "Mode|User|Group" | head -3
debugfs -R "ea_list /app/$SIB" "$IMG" 2>/dev/null | head -3

printf '%s\0' "$LABEL" > "$STAGE/label.bin"
CMDS="$STAGE/debugfs.cmds"
cat > "$CMDS" <<EOF
mkdir /app/$PKG
sif /app/$PKG mode 040755
sif /app/$PKG uid 0
sif /app/$PKG gid 0
ea_set -f $STAGE/label.bin /app/$PKG security.selinux
cd /app/$PKG
write $APK app.apk
sif /app/$PKG/app.apk mode 0100644
sif /app/$PKG/app.apk uid 0
sif /app/$PKG/app.apk gid 0
ea_set -f $STAGE/label.bin /app/$PKG/app.apk security.selinux
EOF
if [ -n "${EXTRA_FILE:-}" ]; then   # optional extra executable placed next to the apk (name = EXTRA_NAME, mode 0755)
  [ -f "$EXTRA_FILE" ] || die "missing EXTRA_FILE $EXTRA_FILE"
  cat >> "$CMDS" <<EOF
write $EXTRA_FILE ${EXTRA_NAME:-extra}
sif /app/$PKG/${EXTRA_NAME:-extra} mode 0100755
sif /app/$PKG/${EXTRA_NAME:-extra} uid 0
sif /app/$PKG/${EXTRA_NAME:-extra} gid 0
ea_set -f $STAGE/label.bin /app/$PKG/${EXTRA_NAME:-extra} security.selinux
EOF
fi
debugfs -w -f "$CMDS" "$IMG" >"$STAGE/debugfs-out.txt" 2>&1 || { tail -20 "$STAGE/debugfs-out.txt"; die "debugfs failed"; }

echo "-- verify"
e2fsck -fn "$IMG" >"$STAGE/fsck-after.txt" 2>&1 && echo "fsck after: clean" || { cat "$STAGE/fsck-after.txt"; die "filesystem not clean after edit"; }
debugfs -R "ls -l /app/$PKG" "$IMG" 2>/dev/null
debugfs -R "ea_list /app/$PKG/app.apk" "$IMG" 2>/dev/null | head -3
debugfs -R "dump /app/$PKG/app.apk $STAGE/app.apk.readback" "$IMG" >/dev/null 2>&1
a=$(sha256sum "$APK" | awk '{print $1}'); b=$(sha256sum "$STAGE/app.apk.readback" | awk '{print $1}')
[ "$a" = "$b" ] || die "APK read back from the image differs from the source"
echo "APK inside the image matches the source ($a)"
if [ -n "${EXTRA_FILE:-}" ]; then
  debugfs -R "dump /app/$PKG/${EXTRA_NAME:-extra} $STAGE/extra.readback" "$IMG" >/dev/null 2>&1
  c1=$(sha256sum "$EXTRA_FILE" | awk '{print $1}'); c2=$(sha256sum "$STAGE/extra.readback" | awk '{print $1}')
  [ "$c1" = "$c2" ] || die "extra file read back from the image differs from the source"
  echo "extra file ${EXTRA_NAME:-extra} inside the image matches the source ($c1)"
  debugfs -R "stat /app/$PKG/${EXTRA_NAME:-extra}" "$IMG" 2>/dev/null | grep -E "Mode|User" | head -2
  debugfs -R "ea_list /app/$PKG/${EXTRA_NAME:-extra}" "$IMG" 2>/dev/null | head -3
fi
[ "$(stat -c %s "$IMG")" = "$(stat -c %s "$OEM_SRC")" ] || die "image size changed"
echo "image size unchanged: $(stat -c %s "$IMG") bytes"

echo; echo "== staged files"
sha256sum "$STAGE/vbmeta_a.patched.bin" "$IMG"
echo "== done. Nothing was written to the clock. Originals in dumps/ were only read."
