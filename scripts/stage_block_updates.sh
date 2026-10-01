#!/usr/bin/env bash
# Stage a system_a copy with update_engine disabled. NO device access; dumps/ is only READ.
#   bash scripts/stage_block_updates.sh
# Adds a `disabled` line to /system/etc/init/update_engine.rc inside a COPY of system_a.bin (debugfs, no mount),
# preserving owner, mode and the SELinux label, then checks fsck/size/content. Output: $STAGE/system_a.noupdate.bin
set -euo pipefail
export PAGER=cat
cd "$(dirname "$0")/.."
STAGE="${STAGE:-$HOME/work/stage_sys}"
SYS_SRC="${SYS_SRC:-dumps/partitions/system_a.bin}"
RC=/system/etc/init/update_engine.rc
mkdir -p "$STAGE"
die() { echo "ABORT: $*"; exit 1; }
for t in debugfs e2fsck python3 sha256sum; do command -v "$t" >/dev/null || die "missing $t"; done
[ -f "$SYS_SRC" ] || die "missing $SYS_SRC"

echo "== input"; sha256sum "$SYS_SRC"
if [ "$SYS_SRC" = dumps/partitions/system_a.bin ]; then
  ( cd dumps && grep -E ' \./partitions/system_a\.bin$' ../dumps.sha256 | sha256sum -c - ) || die "dump hash mismatch"
fi
IMG="$STAGE/system_a.noupdate.bin"
cp "$SYS_SRC" "$IMG"
echo "-- baseline fsck (read-only)"
e2fsck -fn "$IMG" >"$STAGE/fsck-before.txt" 2>&1 && echo clean || { tail -15 "$STAGE/fsck-before.txt"; die "baseline filesystem not clean; not touching it"; }

echo "-- original file"
debugfs -R "stat $RC" "$IMG" 2>/dev/null | grep -E "Mode|User|Group|Size" | head -3
debugfs -R "dump -p $RC $STAGE/orig.rc" "$IMG" >/dev/null 2>&1 || die "cannot read $RC from the image"
debugfs -R "ea_get -f $STAGE/label.bin $RC security.selinux" "$IMG" >/dev/null 2>&1 || die "cannot read the SELinux label"
echo "label: $(tr -d '\0' < "$STAGE/label.bin")"
cat "$STAGE/orig.rc"

python3 - "$STAGE/orig.rc" "$STAGE/new.rc" <<'PY' || die "could not edit the rc text"
import sys, re
src = open(sys.argv[1]).read()
if re.search(r'^\s+disabled\s*$', src, re.M):
    sys.exit("already disabled")
out, done = [], False
for line in src.splitlines(keepends=True):
    out.append(line)
    if not done and re.match(r'^\s+class\s+late_start\s*$', line):
        out.append("    disabled\n")
        done = True
if not done:
    sys.exit("expected '    class late_start' line not found")
open(sys.argv[2], "w").write("".join(out))
PY
echo "-- new file"; cat "$STAGE/new.rc"

ORIG_MODE=$(debugfs -R "stat $RC" "$IMG" 2>/dev/null | awk '/Mode:/ {for (i=1;i<=NF;i++) if ($i=="Mode:") print $(i+1)}')
[[ "$ORIG_MODE" =~ ^[0-7]{3,4}$ ]] || die "could not parse the original file mode (got '$ORIG_MODE')"
PERM="${ORIG_MODE: -3}"
cat > "$STAGE/debugfs.cmds" <<CMDS
rm $RC
cd /system/etc/init
write $STAGE/new.rc update_engine.rc
sif $RC mode 0100$PERM
sif $RC uid 0
sif $RC gid 0
ea_set -f $STAGE/label.bin $RC security.selinux
CMDS
debugfs -w -f "$STAGE/debugfs.cmds" "$IMG" >"$STAGE/debugfs-out.txt" 2>&1 || { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs failed"; }

echo "-- verify"
e2fsck -fn "$IMG" >"$STAGE/fsck-after.txt" 2>&1 && echo "fsck after: clean" || { tail -15 "$STAGE/fsck-after.txt"; die "filesystem not clean after edit"; }
debugfs -R "stat $RC" "$IMG" 2>/dev/null | grep -E "Mode|User|Group|Size" | head -3
NEW_MODE=$(debugfs -R "stat $RC" "$IMG" 2>/dev/null | awk '/Mode:/ {for (i=1;i<=NF;i++) if ($i=="Mode:") print $(i+1)}')
[ "${NEW_MODE: -3}" = "$PERM" ] && echo "mode preserved: $NEW_MODE" || die "mode changed: $ORIG_MODE -> $NEW_MODE"
debugfs -R "ea_get -f $STAGE/label.after $RC security.selinux" "$IMG" >/dev/null 2>&1
cmp -s "$STAGE/label.bin" "$STAGE/label.after" && echo "label preserved: $(tr -d '\0' < "$STAGE/label.after")" || die "label changed"
debugfs -R "dump $RC $STAGE/readback.rc" "$IMG" >/dev/null 2>&1
cmp -s "$STAGE/new.rc" "$STAGE/readback.rc" && echo "file content inside image matches the edited text" || die "readback differs"
diff "$STAGE/orig.rc" "$STAGE/readback.rc" || true
[ "$(stat -c %s "$IMG")" = "$(stat -c %s "$SYS_SRC")" ] || die "image size changed"
echo "image size unchanged: $(stat -c %s "$IMG") bytes"
echo; echo "== staged"; sha256sum "$IMG"
echo "== done. Nothing was written to the clock. dumps/ was only read."
