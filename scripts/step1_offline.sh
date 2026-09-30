#!/usr/bin/env bash
# Phase 3 Step 1: offline analysis of our own dumps. NO device access. Read-only loop mounts (ro,noload).
# Output is also saved to logs/step1-offline.txt (git-ignored). Run from anywhere: bash scripts/step1_offline.sh
set -u
cd "$(dirname "$0")/.."
mkdir -p logs
MNT="$HOME/mnt"
exec > >(tee logs/step1-offline.txt) 2>&1

echo "== Step 1 offline analysis $(date -u +%FT%TZ)"
for p in system_a vendor_a oem_a factory; do
  echo "-- file $p"; file "dumps/partitions/$p.bin"
done

inspect() {
  local name=$1 dir="$MNT/$1"
  mkdir -p "$dir"
  echo; echo "===== $name ====="
  if sudo mount -o ro,noload,loop "dumps/partitions/$name.bin" "$dir" 2>&1; then
    echo "-- top level"; ls -la "$dir" | head -40
    echo "-- props"
    grep -hE "ro\.build\.(fingerprint|version\.(sdk|release)|type|tags)|ro\.product\.(device|model|name)|ro\.debuggable|ro\.adb\.secure|ro\.secure" \
      "$dir"/build.prop "$dir"/system/build.prop 2>/dev/null | sort -u
    echo "-- apps (priv-app / app)"
    ls "$dir"/priv-app "$dir"/app "$dir"/system/priv-app "$dir"/system/app 2>/dev/null
    echo "-- webview"
    find "$dir" -maxdepth 4 -iname "*webview*" 2>/dev/null | head
    sudo umount "$dir"
  else
    echo "could not mount $name read-only (sparse image or not ext4? see 'file' output above)"
  fi
}

inspect system_a
inspect vendor_a
inspect oem_a

echo; echo "===== factory ====="
mkdir -p "$MNT/factory"
if sudo mount -o ro,noload,loop dumps/partitions/factory.bin "$MNT/factory" 2>&1; then
  find "$MNT/factory" -maxdepth 3 | head -60
  echo "-- *.prop / *.txt contents (REVIEW before pasting: may contain IDs)"
  find "$MNT/factory" -maxdepth 3 -type f \( -name '*.prop' -o -name '*.txt' \) -size -64k -print -exec cat {} \;
  sudo umount "$MNT/factory"
else
  echo "could not mount factory read-only (see 'file' output above)"
fi

echo; echo "===== avbtool ====="
if command -v avbtool >/dev/null 2>&1; then
  avbtool info_image --image dumps/partitions/vbmeta_a.bin
else
  echo "avbtool not installed (optional; Step 1 can finish without it)"
fi

echo; echo "===== dump integrity (must print 0) ====="
( cd dumps && sha256sum -c ../dumps.sha256 | grep -vc ': OK' )
echo "== done"
