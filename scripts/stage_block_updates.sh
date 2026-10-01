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
E2FSCK="${E2FSCK:-e2fsck}"
# keep only the problem lines of an fsck report (drop version, pass headers, blank lines and the files/blocks summary)
norm_fsck() { { grep -v -E '^e2fsck |^Pass [0-9]|^$|^[^ ]*: [0-9]+/[0-9]+ files' "$1" || true; } | sort; }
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
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-before.txt" 2>&1; BASE_RC=$?; set -e
norm_fsck "$STAGE/fsck-before.txt" > "$STAGE/fsck-before.norm"
if [ "$BASE_RC" = 0 ]; then echo clean
else
  echo "baseline fsck exit code $BASE_RC with these pre-existing warnings (they are in the stock image; we only require that the edit adds none):"
  cat "$STAGE/fsck-before.norm"
  [ "$BASE_RC" -le 4 ] || die "baseline fsck failed badly (exit $BASE_RC); not touching it"
fi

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
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-after.txt" 2>&1; AFTER_RC=$?; set -e
norm_fsck "$STAGE/fsck-after.txt" > "$STAGE/fsck-after.norm"
NEW_PROBLEMS=$(comm -13 "$STAGE/fsck-before.norm" "$STAGE/fsck-after.norm")
if [ -n "$NEW_PROBLEMS" ] || [ "$AFTER_RC" -gt "$BASE_RC" ]; then
  echo "NEW fsck problems introduced by the edit:"; echo "$NEW_PROBLEMS"
  tail -15 "$STAGE/fsck-after.txt"; die "the edit made the fsck result worse (exit $BASE_RC -> $AFTER_RC)"
fi
GONE=$(comm -23 "$STAGE/fsck-before.norm" "$STAGE/fsck-after.norm")
if [ -n "$GONE" ] || [ "$AFTER_RC" -lt "$BASE_RC" ]; then
  echo "fsck after: no new problems; the pre-existing warning(s) disappeared (debugfs rewrote the bitmaps): exit $BASE_RC -> $AFTER_RC"
else
  echo "fsck after: same result as before the edit (exit $AFTER_RC, no new problems)"
fi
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
