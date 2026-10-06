#!/usr/bin/env bash
# Stage oem_a from the STOCK dump, optionally with some packages removed (NO device access).
# Why: (1) the modified oem_a still carries a second copy of our app (/app/com.chris.hello), which confused Android's package records;
#      restoring the stock image removes it. (2) Optionally remove a package that misbehaves, e.g. the Cast runtime
#      com.google.android.apps.mediashell, which crash-loops and fills /data with crash dumps.
#   REMOVE_PKGS="com.google.android.apps.mediashell" bash scripts/stage_oem_trim.sh      # remove it
#   bash scripts/stage_oem_trim.sh                                                       # no removal: a verified copy of the stock dump
# Output: $STAGE/oem_a.trim.bin (default STAGE=~/work/stage_oem). With no REMOVE_PKGS it equals the stock dump: write dumps/partitions/oem_a.bin instead.
set -euo pipefail
export PAGER=cat
cd "$(dirname "$0")/.."
STAGE="${STAGE:-$HOME/work/stage_oem}"
SRC="${OEM_SRC:-dumps/partitions/oem_a.bin}"
REMOVE_PKGS="${REMOVE_PKGS:-}"
E2FSCK="${E2FSCK:-e2fsck}"
die() { echo "ABORT: $*"; exit 1; }
for t in debugfs e2fsck sha256sum; do command -v "$t" >/dev/null || die "missing $t"; done
[ -f "$SRC" ] || die "missing $SRC"
mkdir -p "$STAGE"
sha=$(sha256sum "$SRC" | awk '{print $1}'); echo "source: $SRC  sha256 $sha"
case "$sha" in b75e38d8*16e73) echo "(matches the recorded stock oem_a dump)";; *) [ "${SKIP_SRC_CHECK:-0}" = 1 ] || die "source is not the stock oem_a dump (b75e38d8…16e73)";; esac
IMG="$STAGE/oem_a.trim.bin"; cp "$SRC" "$IMG"
echo "-- packages in the image:"; { debugfs -R "ls -p /app" "$IMG" 2>/dev/null; debugfs -R "ls -p /priv-app" "$IMG" 2>/dev/null; } | awk -F/ '$6!="" && $6!="." && $6!=".." {print "   " $6}' | sort
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-before.txt" 2>&1; BASE_RC=$?; set -e
echo "baseline fsck exit $BASE_RC"; [ "$BASE_RC" -le 4 ] || die "baseline fsck failed badly"
: > "$STAGE/debugfs.cmds"
# recursive delete: files/symlinks first, then the directories (debugfs has no rm -r)
rm_tree() { # $1 = absolute path of a directory in the image
  local d="$1" line mode name
  while IFS= read -r line; do
    mode=$(echo "$line" | awk -F/ '{print $3}'); name=$(echo "$line" | awk -F/ '{print $6}')
    [ -n "$name" ] && [ "$name" != "." ] && [ "$name" != ".." ] || continue
    case "$mode" in 04*|4*) rm_tree "$d/$name";; *) echo "rm $d/$name" >> "$STAGE/debugfs.cmds";; esac
  done < <(debugfs -R "ls -p $d" "$IMG" 2>/dev/null)
  echo "rmdir $d" >> "$STAGE/debugfs.cmds"
}
for pkg in $REMOVE_PKGS; do
  found=0
  for parent in /app /priv-app; do
    if debugfs -R "stat $parent/$pkg" "$IMG" 2>&1 | grep -q '^Inode:'; then found=1; echo "-- removing $parent/$pkg"; rm_tree "$parent/$pkg"; fi
  done
  [ "$found" = 1 ] || die "$pkg is not in the image (see the list above)"
done
if [ -s "$STAGE/debugfs.cmds" ]; then
  debugfs -w -f "$STAGE/debugfs.cmds" "$IMG" >"$STAGE/debugfs-out.txt" 2>&1 || { tail -15 "$STAGE/debugfs-out.txt"; die "debugfs failed"; }
  # every command echoes as "debugfs: <cmd>"; any other non-empty line is an error message
  if grep -v -E '^debugfs|^$' "$STAGE/debugfs-out.txt" | grep -q .; then tail -15 "$STAGE/debugfs-out.txt"; die "debugfs reported a problem"; fi
fi
echo "-- verify"
# debugfs may leave blocks marked used in the bitmap after a delete (a harmless leak). Repair ONLY that kind of difference, on the staged copy.
if [ -n "$REMOVE_PKGS" ]; then
  set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-mid.txt" 2>&1; MID_RC=$?; set -e
  if [ "$MID_RC" != 0 ]; then
    echo "fsck after the removal found differences (exit $MID_RC); allowed to repair only bitmap/count differences:"
    grep -v -E '^e2fsck |^Pass [0-9]|^$' "$STAGE/fsck-mid.txt" | head -12
    if grep -i -E "illegal|duplicate|corrupt|bad |has [0-9]+ block|deleted/unused|disconnected|entry '|inode [0-9]+ " "$STAGE/fsck-mid.txt" | grep -v -i "free inodes count\|free blocks count" | grep -q .; then die "fsck found something other than bitmap/count differences; not repairing"; fi
    set +e; "$E2FSCK" -fy "$IMG" >"$STAGE/fsck-repair.txt" 2>&1; set -e
    echo "repaired bitmap differences on the staged copy"
  fi
fi
set +e; "$E2FSCK" -fn "$IMG" >"$STAGE/fsck-after.txt" 2>&1; AFTER_RC=$?; set -e
[ "$AFTER_RC" -le "$BASE_RC" ] || { tail -15 "$STAGE/fsck-after.txt"; die "fsck got worse ($BASE_RC -> $AFTER_RC)"; }
echo "fsck after: exit $AFTER_RC (was $BASE_RC)"
# everything except the removed packages must be exactly as in the source (path, mode, size)
tree() { local img="$1" d="$2" line mode name size
  while IFS= read -r line; do
    mode=$(awk -F/ '{print $3}' <<<"$line"); name=$(awk -F/ '{print $6}' <<<"$line"); size=$(awk -F/ '{print $7}' <<<"$line")
    [ -n "$name" ] && [ "$name" != "." ] && [ "$name" != ".." ] || continue
    echo "$d/$name|$mode|$size"
    case "$mode" in 04*|4*) tree "$img" "$d/$name";; esac
  done < <(debugfs -R "ls -p $d" "$img" 2>/dev/null); }
{ tree "$SRC" ""; } > "$STAGE/tree.src"; { tree "$IMG" ""; } > "$STAGE/tree.new"
cp "$STAGE/tree.src" "$STAGE/tree.src.f"
for pkg in $REMOVE_PKGS; do grep -v -E "^/(app|priv-app)/$pkg(/|\|)" "$STAGE/tree.src.f" > "$STAGE/tree.src.g"; mv "$STAGE/tree.src.g" "$STAGE/tree.src.f"; done
if diff -q "$STAGE/tree.src.f" "$STAGE/tree.new" >/dev/null; then echo "all other files are identical to the source ($(wc -l < "$STAGE/tree.new") entries)"; else diff "$STAGE/tree.src.f" "$STAGE/tree.new" | head; die "files other than the removed packages differ from the source"; fi
for pkg in $REMOVE_PKGS; do for parent in /app /priv-app; do
  debugfs -R "stat $parent/$pkg" "$IMG" 2>&1 | grep -q '^Inode:' && die "$parent/$pkg still exists"; done; done
echo "-- packages left:"; { debugfs -R "ls -p /app" "$IMG" 2>/dev/null; debugfs -R "ls -p /priv-app" "$IMG" 2>/dev/null; } | awk -F/ '$6!="" && $6!="." && $6!=".." {print "   " $6}' | sort
[ "$(stat -c %s "$IMG")" = "$(stat -c %s "$SRC")" ] || die "image size changed"
echo; echo "== staged"; sha256sum "$IMG"
[ -n "$REMOVE_PKGS" ] || echo "(no packages removed: this equals the stock dump; to restore stock use dumps/partitions/oem_a.bin)"
echo "== done. Nothing was written to the clock."
