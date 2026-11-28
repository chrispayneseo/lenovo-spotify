#!/usr/bin/env bash
# Run this ON A MAC that runs the deck agent: pulls the latest agent code, copies it to ~/deck-agent,
# runs the agent's tests, restarts the agent and shows its log. Your config (~/.config/deck-agent) is never touched.
#   bash ~/lenovo-spotify-deck/tools/deck-agent/update_mac.sh
# Settings: REPO (default ~/lenovo-spotify-deck), DEST (default ~/deck-agent).
set -euo pipefail
REPO="${REPO:-$HOME/lenovo-spotify-deck}"
DEST="${DEST:-$HOME/deck-agent}"
git -C "$REPO" pull --ff-only
mkdir -p "$DEST"
cp "$REPO"/tools/deck-agent/*.py "$REPO"/tools/deck-agent/*.json "$REPO"/tools/deck-agent/*.plist "$REPO"/tools/deck-agent/README.md "$DEST"/
python3 "$DEST/test_deck_agent.py" >/dev/null && echo "agent tests passed"
launchctl kickstart -k "gui/$(id -u)/com.chris.deck-agent" && echo "agent restarted"
sleep 3
tail -4 "$HOME/Library/Logs/deck-agent.log"
