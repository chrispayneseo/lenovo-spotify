#!/usr/bin/env bash
# Build a SECRET-FREE update APK, write the signed manifest, and put both in the update repo working copy.
#   bash tools/update/make_update.sh [notes text]
# Before: bump android:versionCode (and versionName) in apps/clock/AndroidManifest.xml; the clock only installs a HIGHER versionCode.
# Needs: the key pair from keygen.sh, the patched librespot (~/work/librespot-patched/librespot.stripped), and a git clone of the public
# update repo at $UPD_REPO (default ~/work/lenovo-spotify-updates; a plain folder is fine if you upload by hand). Nothing here touches the clock.
set -euo pipefail
cd "$(dirname "$0")/../.."
D="${CLOCK_PRIVATE:-$HOME/work/clock-private}"
UPD_REPO="${UPD_REPO:-$HOME/work/lenovo-spotify-updates}"
BT=/usr/lib/android-sdk/build-tools/debian
die() { echo "ABORT: $*"; exit 1; }
[ -f "$D/update_key.pem" ] || die "no signing key (run tools/update/keygen.sh)"
[ -d "$UPD_REPO" ] || die "no output folder at $UPD_REPO (mkdir -p it, or git clone your public updates repo there)"
NOTES="${1:-}"

NO_CONFIG=1 apps/clock/build.sh 2>&1 | grep -E "librespot bundled|update public|versionCode|clock.apk|WARNING|ABORT|error" || true
APK=apps/clock/build/clock.apk
unzip -l "$APK" | grep -q "assets/config.json" && die "the update APK contains a config.json (secrets); it must be built with NO_CONFIG=1"
unzip -l "$APK" | grep -q "assets/update_pub.der" || die "the APK has no update public key; run keygen.sh first and rebuild"
VC=$("$BT/aapt" dump badging "$APK" | sed -n "s/.*versionCode='\([0-9]*\)'.*/\1/p" | head -1)
VN=$("$BT/aapt" dump badging "$APK" | sed -n "s/.*versionName='\([^']*\)'.*/\1/p" | head -1)
[ -n "$VC" ] || die "cannot read versionCode"
SHA=$(sha256sum "$APK" | cut -d' ' -f1)
NAME="app-$VC.apk"
cp "$APK" "$UPD_REPO/$NAME"
python3 - "$UPD_REPO/manifest.json" "$VC" "$VN" "$NAME" "$SHA" "$NOTES" "$UPD_REPO/voice.json" <<'PY'
import json, os, sys, time
path, vc, vn, name, sha, notes, voice = sys.argv[1:8]
m = {"versionCode": int(vc), "versionName": vn, "apkUrl": name, "apkSha256": sha, "notes": notes,
     "published": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
if os.path.exists(voice):          # written by tools/vosk/prepare_model.sh: where the speech model lives + its SHA-256 (signed with the manifest)
    m["voice"] = json.load(open(voice))
json.dump(m, open(path, "w"), indent=1)
PY
openssl dgst -sha256 -sign "$D/update_key.pem" "$UPD_REPO/manifest.json" | base64 -w0 > "$UPD_REPO/manifest.sig"
# self-check with the public key
openssl dgst -sha256 -verify <(openssl rsa -in "$D/update_key.pem" -pubout 2>/dev/null) -signature <(base64 -d < "$UPD_REPO/manifest.sig") "$UPD_REPO/manifest.json"
# keep only this and the previous APK in the repo
ls -1 "$UPD_REPO"/app-*.apk | sort -t- -k2 -n | head -n -2 | xargs -r rm -f
echo
echo "== update v$VC ($VN) ready in $UPD_REPO"
sha256sum "$UPD_REPO/$NAME" "$UPD_REPO/manifest.json"
if [ -d "$UPD_REPO/.git" ]; then
  echo "Publish:  cd $UPD_REPO && git add -A && git commit -m 'update v$VC' && git push"
else
  echo "Publish by hand: open your public update repo on github.com -> Add file -> Upload files, and upload these three files from $UPD_REPO:"
  echo "    manifest.json   manifest.sig   $NAME      (voice.json stays local: it only feeds the manifest)"
  echo "then Commit changes. (Upload the APK first and the manifest last, so the clock never sees a manifest whose APK is missing.)"
fi
