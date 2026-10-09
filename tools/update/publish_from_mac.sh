#!/usr/bin/env bash
# Run this ON THE MACBOOK. Builds the clock update on the Dell over ssh, copies the three files to
# ~/Downloads/clock-update, checks that they belong together, and opens the folder.
#   bash tools/update/publish_from_mac.sh [--push] "what changed"
# Without --push: then upload to the public update repo on github.com by hand: app-N.apk FIRST, then manifest.json + manifest.sig.
# With --push: also commits and pushes them for you, from a clone of the update repo (default ~/lenovo-spotify-updates; set it up once, see
#   tools/update/README-push.md): the APK in one commit, then the manifest in a second one, then older APKs are removed (the newest two stay; written for macOS, whose head has no negative counts).
# (Bump android:versionCode in apps/clock/AndroidManifest.xml and push it before running this.)
# Settings (environment variables): DELL (default chris@alfred), OUT (default ~/Downloads/clock-update).
set -euo pipefail
PUSH=0
if [ "${1:-}" = "--push" ]; then PUSH=1; shift; fi
DELL="${DELL:-chris@alfred}"
NOTES="${1:-Clock update}"
UPD_CLONE="${UPD_CLONE:-$HOME/lenovo-spotify-updates}"
OUT="${OUT:-$HOME/Downloads/clock-update}"
REPO="lenovo-spotify"                       # the clone on the Dell, in its home folder
UPD="work/lenovo-spotify-updates"           # where make_update.sh puts the files, relative to the Dell's home

echo "== 1/4 building on $DELL (it may ask for the Dell password)"
ssh "$DELL" "cd ~/$REPO && git pull --ff-only && bash tools/update/make_update.sh $(printf %q "$NOTES")"

echo "== 2/4 finding the new APK"
APK="$(ssh "$DELL" "ls -1 ~/$UPD/app-*.apk | sed 's|.*/||' | sort -t- -k2 -n | tail -1")"
[ -n "$APK" ] || { echo "ABORT: no app-*.apk on the Dell"; exit 1; }
echo "   $APK"

echo "== 3/4 copying to $OUT"
mkdir -p "$OUT"
rm -f "$OUT"/app-*.apk "$OUT"/manifest.json "$OUT"/manifest.sig
scp "$DELL:$UPD/$APK" "$DELL:$UPD/manifest.json" "$DELL:$UPD/manifest.sig" "$OUT/"

echo "== 4/4 checking the files belong together"
WANT="$(python3 -c 'import json,sys; m=json.load(open(sys.argv[1])); print(m["versionCode"], m["apkSha256"], m["apkUrl"])' "$OUT/manifest.json")"
VC="${WANT%% *}"; REST="${WANT#* }"; SHA="${REST%% *}"; URL="${REST#* }"
GOT="$(shasum -a 256 "$OUT/$APK" | cut -d' ' -f1)"
[ "$URL" = "$APK" ] || { echo "ABORT: manifest points at $URL but the APK is $APK"; exit 1; }
[ "$SHA" = "$GOT" ] || { echo "ABORT: APK hash does not match the manifest"; exit 1; }
[ -s "$OUT/manifest.sig" ] || { echo "ABORT: manifest.sig is empty"; exit 1; }

if [ "$PUSH" = 1 ]; then
  echo "== pushing to the update repo ($UPD_CLONE)"
  [ -d "$UPD_CLONE/.git" ] || { echo "ABORT: $UPD_CLONE is not a clone of the update repo. See tools/update/README-push.md (one-time setup)."; exit 1; }
  git -C "$UPD_CLONE" pull --ff-only -q
  cp "$OUT/$APK" "$UPD_CLONE/$APK"
  git -C "$UPD_CLONE" add "$APK"
  git -C "$UPD_CLONE" commit -q -m "Add $APK" || true
  git -C "$UPD_CLONE" push -q                               # the APK is public first...
  cp "$OUT/manifest.json" "$OUT/manifest.sig" "$UPD_CLONE/"
  git -C "$UPD_CLONE" add manifest.json manifest.sig
  git -C "$UPD_CLONE" commit -q -m "Manifest for version $VC" || true
  git -C "$UPD_CLONE" push -q                               # ...and only then the manifest that points at it
  OLD="$(cd "$UPD_CLONE" && ls -1 app-*.apk | sed 's/^app-//; s/\.apk$//' | sort -n | sed '$d' | sed '$d' | sed 's/^/app-/; s/$/.apk/')"
  if [ -n "$OLD" ]; then (cd "$UPD_CLONE" && echo "$OLD" | xargs git rm -q && git commit -q -m "Remove old APKs" && git push -q); fi
  echo "pushed: $APK, then the manifest for version $VC"
fi
echo
echo "OK: version $VC is ready in $OUT"
if [ "$PUSH" = 1 ]; then
  echo "Published. Leave the clock powered until its log view shows version $VC healthy."
else
  echo "Upload to github.com (chrispayneseo/spotify-lonovo), in this order:"
  echo "   1. $APK                         -> Commit changes"
  echo "   2. manifest.json + manifest.sig  -> Commit changes"
  echo "Then leave the clock powered until its log view shows version $VC healthy."
fi
command -v open >/dev/null && open "$OUT" || true
