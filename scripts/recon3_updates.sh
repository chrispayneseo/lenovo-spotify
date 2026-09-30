#!/usr/bin/env bash
# Offline recon #3 (NO device access): how does this clock fetch and apply OTA updates? Read-only mount of system_a.
# Output also saved to logs/recon3.txt.   bash scripts/recon3_updates.sh
export PAGER=cat
cd "$(dirname "$0")/.."
mkdir -p logs
exec > >(tee logs/recon3.txt) 2>&1
MNT="$HOME/mnt"; P=system_a
echo "== recon3 $(date -u +%FT%TZ)"
if mountpoint -q "$MNT/$P" 2>/dev/null; then echo "ABORT: $MNT/$P already mounted; run: sudo umount $MNT/$P"; exit 1; fi
mkdir -p "$MNT/$P"
trap 'mountpoint -q "$MNT/$P" 2>/dev/null && sudo umount "$MNT/$P"' EXIT
sudo mount -o ro,noload,loop "dumps/partitions/$P.bin" "$MNT/$P" || { echo "ABORT: mount failed"; exit 1; }
S="$MNT/$P/system"

echo; echo "===== update_engine service definition ====="
sudo cat "$S/etc/init/update_engine.rc"
echo; echo "-- update_engine files"
sudo ls -la "$S/bin/update_engine" "$S/bin/update_engine_client" "$S/etc/update_engine" 2>&1 | head -12
sudo find "$S/etc" -maxdepth 2 \( -iname '*update*' -o -iname '*ota*' \) 2>/dev/null | head

echo; echo "===== hostnames / URLs inside update_engine ====="
sudo strings -n 8 "$S/bin/update_engine" | grep -i -E "https?://|\.com|\.net|omaha" | sort -u | head -30

echo; echo "===== CustomCheckin / CustomCheckinService ====="
sudo ls -la "$S"/priv-app/CustomCheckin* 2>&1 | head -12
for a in "$S"/priv-app/CustomCheckin/*.apk "$S"/priv-app/CustomCheckinService/*.apk; do
  [ -f "$a" ] && { echo "-- $a"; sudo aapt dump badging "$a" 2>/dev/null | head -2; }
done
sudo strings -n 8 "$S"/priv-app/CustomCheckin*/oat/arm/*.vdex 2>/dev/null | grep -E "https?://|googleapis|google\.com|gstatic|checkin" | sort -u | head -40

echo; echo "===== GMS core for Things: update/ota/checkin hostnames ====="
sudo strings -n 8 "$S"/priv-app/PrebuiltGmsCoreThings/oat/arm/*.vdex 2>/dev/null \
  | grep -E "https?://[A-Za-z0-9.-]+" | grep -i -E "ota|update|checkin|provision|androidthings|things|clients[0-9]?\.google|android\.googleapis" | sort -u | head -60

echo; echo "===== other hints ====="
sudo cat "$S/etc/hosts" 2>/dev/null
sudo grep -rn -i -E "update_engine|UpdateEngine|SystemUpdate" "$S/etc/permissions" "$S/etc/sysconfig" 2>/dev/null | head
echo "== done (unmounting)"
