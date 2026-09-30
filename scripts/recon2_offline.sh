#!/usr/bin/env bash
# Offline recon #2 (NO device access): light sensor, WebView version, updater/OTA clues.
# Read-only loop mounts of dumps/partitions/{system_a,vendor_a,oem_a}.bin under ~/mnt. Output also saved to logs/recon2.txt.
#   bash scripts/recon2_offline.sh
export PAGER=cat
cd "$(dirname "$0")/.."
mkdir -p logs
exec > >(tee logs/recon2.txt) 2>&1
MNT="$HOME/mnt"
echo "== recon2 $(date -u +%FT%TZ)"

for p in system_a vendor_a oem_a; do
  if mountpoint -q "$MNT/$p" 2>/dev/null; then echo "ABORT: $MNT/$p is already mounted; run: sudo umount $MNT/$p"; exit 1; fi
  mkdir -p "$MNT/$p"
done
cleanup() { for p in system_a vendor_a oem_a; do mountpoint -q "$MNT/$p" 2>/dev/null && sudo umount "$MNT/$p"; done; }
trap cleanup EXIT

for p in system_a vendor_a oem_a; do
  sudo mount -o ro,noload,loop "dumps/partitions/$p.bin" "$MNT/$p" || { echo "ABORT: could not mount $p"; exit 1; }
done
S="$MNT/system_a/system"; V="$MNT/vendor_a"; O="$MNT/oem_a"

echo; echo "===== 1. Light / ambient sensor clues ====="
echo "-- permission/feature files mentioning sensors"
sudo ls "$S/etc/permissions" "$V/etc/permissions" 2>/dev/null | grep -i -E "sensor|light" 
echo "-- system features list lines about sensors"
sudo grep -h -i -E "sensor" "$S"/etc/permissions/*.xml "$V"/etc/permissions/*.xml 2>/dev/null | sort -u | head -20
echo "-- sensor libraries/HAL files"
sudo find "$V"/lib* "$V"/bin "$S"/lib* "$S"/bin -maxdepth 3 -iname '*sensor*' 2>/dev/null | head -30
echo "-- vendor manifest sensors entries"
sudo grep -n -i -B2 -A6 "sensors" "$V/manifest.xml" 2>/dev/null | head -30
echo "-- device tree strings (oem_a/kernel.dtb) that look like light/prox sensors or I2C parts"
sudo strings -n 4 "$O/kernel.dtb" 2>/dev/null | grep -i -E "light|alsps|als|ltr5|ltr3|stk3|tcs3|apds|cm3|isl29|ap3216|tmd|bh1750|proximity|sensor" | sort -u | head -40

echo; echo "===== 2. WebView ====="
sudo aapt dump badging "$S/app/webview/webview.apk" 2>/dev/null | head -3
sudo ls -la "$S/app/webview" 2>/dev/null

echo; echo "===== 3. Updater / OTA clues ====="
echo "-- app folders with update/ota/checkin/gms/things/setup in the name"
sudo ls "$S/app" "$S/priv-app" "$O/app" "$O/priv-app" 2>/dev/null | grep -i -E "update|ota|checkin|gms|things|setup|provision|initializer|device" | sort -u
echo "-- update-related props"
sudo grep -h -i -E "update|ota" "$S/build.prop" "$MNT/system_a/default.prop" "$V/build.prop" "$O/oem.prop" 2>/dev/null | sort -u | head -20
echo "-- init services mentioning update/ota"
sudo grep -rn -i -E "update_engine|recovery|ota" "$S/etc/init" "$V/etc/init" "$MNT/system_a"/*.rc 2>/dev/null | head -20
echo "-- oem.prop (oem_a)"
sudo cat "$O/oem.prop" 2>/dev/null

echo; echo "===== 4. Integrity of the three dump files (must say OK) ====="
( cd dumps && grep -E ' \./partitions/(system_a|vendor_a|oem_a)\.bin$' ../dumps.sha256 | sha256sum -c - )
echo "== done (unmounting)"
