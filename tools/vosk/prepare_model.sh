#!/usr/bin/env bash
# Prepare the Vosk speech model for the clock. Run on the Dell (any computer with internet).
#   bash tools/vosk/prepare_model.sh
# 1. downloads the small English model zip (about 40 MB) from alphacephei.com, 2. prints its SHA-256,
# 3. writes ~/work/lenovo-spotify-updates/voice.json (model URL + hash) which tools/update/make_update.sh puts, signed, into manifest.json.
# YOU then upload the zip once as a GitHub Release asset of the public update repo (the clock downloads it from there):
#   github.com/chrispayneseo/spotify-lonovo -> Releases -> Draft a new release -> tag "model" -> attach the zip -> Publish.
set -euo pipefail
OUT="${UPD_REPO:-$HOME/work/lenovo-spotify-updates}"
REPO_URL="${MODEL_REPO_URL:-https://github.com/chrispayneseo/spotify-lonovo}"
MODEL=vosk-model-small-en-us-0.15
mkdir -p "$OUT" "$HOME/work/vosk"
ZIP="$HOME/work/vosk/$MODEL.zip"
[ -f "$ZIP" ] || curl -fL -o "$ZIP" "https://alphacephei.com/vosk/models/$MODEL.zip"
SHA=$(sha256sum "$ZIP" | cut -d' ' -f1)
ls -l "$ZIP"; echo "sha256 $SHA"
unzip -l "$ZIP" | grep -q "am/final.mdl" || { echo "ABORT: this zip has no am/final.mdl, wrong file?"; exit 1; }
python3 - "$OUT/voice.json" "$REPO_URL/releases/download/model/$MODEL.zip" "$SHA" <<'PY'
import json, sys
json.dump({"modelUrl": sys.argv[2], "modelSha256": sys.argv[3]}, open(sys.argv[1], "w"), indent=1)
PY
cat "$OUT/voice.json"
echo
echo "Now upload $ZIP as a release asset: $REPO_URL/releases/new  (tag: model, attach the zip, Publish release)"
echo "Then run tools/update/make_update.sh again so manifest.json carries the model address."
