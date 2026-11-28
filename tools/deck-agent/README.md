# Deck agent (Mac side of the clock's Stream Deck page)

Plan: `apps/clock/DECK-PLAN.md`. This is phase 1: the agent only. The clock page comes next.

The agent runs on a MacBook, makes outbound connections only (ntfy), runs a fixed whitelist of named actions when the clock asks, and reports whether the Mac is **docked** (connected by Ethernet). Standard library only; Python 3 from Xcode tools (`/usr/bin/python3`) is enough.

## What it does
- **Dock detection** (`dock.py`): read-only. Takes every hardware port from `networksetup -listallhardwareports` except Wi-Fi, Thunderbolt, bridge, iPhone USB and VPN (adapters are often named after their chip, e.g. `AX88179A`), and counts one as docked when `ifconfig <dev>` shows `status: active`, an Ethernet media line (e.g. `1000baseT`) and a real IPv4 address (link-local 169.254 does not count). A change must hold for 3 s before it is reported. Wi-Fi is left alone.
- **State message** on `<prefix>-<mac>-state`: `docked`, `dockedSince`, `actions` it supports, `micMuted`, `online`. Sent at start, on any change, after waking from sleep, after each command, and every `heartbeat_interval` seconds (default 600; keep it high to stay inside ntfy.sh free limits, check their current numbers). A clean shutdown sends `online:false`. The clock should treat a state older than about 3 intervals as "unknown".
- **Commands** on `<prefix>-<mac>-cmd`: JSON `{type:"cmd", v:1, id, action, arg, ts, sig}`. `sig` is HMAC-SHA256 over the canonical JSON (sorted keys, no spaces, without `sig`) with the shared secret. Rejected if the signature is wrong, `ts` is older than 30 s, the id was seen before, or the action is not in the whitelist or not enabled in this Mac's config. Each command gets a signed `ack`.
- **Whitelist** (the only things it can ever do): `open_spotify`, `open_pocketcasts`, `open_website` (arg = a name in `sites`, https only), `open_claude_new`, `open_chatgpt_new`, `open_terminal`, `mic_toggle` (input volume 0 and back), `open_alfred` (by Chrome-app bundle id). No shell, no free-form arguments. The work Mac's config simply omits actions it should not have.

## Set up on the personal Mac
1. Copy this folder to `~/deck-agent`.
2. Create the config with fresh secrets: `python3 ~/deck-agent/deck_agent.py init personal <alfred-bundle-id>` (writes `~/.config/deck-agent/config.json`, mode 600, refuses to overwrite). Then edit `sites` in that file. Never commit or share it; the secret and topic are what protect the Mac. (`config.example.json` shows the fields.)
3. Check dock detection (read-only): `python3 ~/deck-agent/deck_agent.py status` with the cable in, then out.
4. Run in the foreground first: `python3 ~/deck-agent/deck_agent.py run`. It logs docked changes and every command it accepts or rejects.
5. When happy: copy `com.chris.deck-agent.plist` to `~/Library/LaunchAgents/` (fix the paths/username), then `launchctl load ~/Library/LaunchAgents/com.chris.deck-agent.plist`.

## Point the clock at this Mac
On the Mac: `python3 ~/deck-agent/deck_agent.py clock-command` prints one `adb shell am broadcast ...` line that contains this Mac's topic prefix and secret. Copy it to the Dell (the machine whose ADB key the clock trusts, see OPERATIONS.md), `adb connect <clock-ip>:5555`, and run it there. Do it once per Mac (the work Mac later, with its own config). The clock then shows a Stream Deck page after the weather page (needs clock app v40 or later). Remove a Mac with `--es mac work --es clear 1` in place of prefix/secret.

## Test the actions by hand (before the clock exists)
```
python3 - <<'PY'
import sys, time, uuid, json, urllib.request
sys.path.insert(0, "/Users/chris/deck-agent"); import deck_agent as da
cfg = da.load_config(); cmd_topic, _ = da.topics(cfg)
da.publish(cfg, cmd_topic, da.signed(cfg["secret"], {"type": "cmd", "v": 1, "id": uuid.uuid4().hex, "action": "open_spotify", "arg": None, "ts": int(time.time())}))
PY
```
Replace `open_spotify` with each action in turn.

## Claude / ChatGPT "new chat" deep links
By default those two buttons just open the app. To see whether an app registers a URL scheme: `python3 deck_agent.py urlschemes /Applications/Claude.app` (read-only; same for ChatGPT). If a scheme looks right, test it by hand (`open "<scheme>://..."`); if it opens a new chat, put it in `claude_new_url` / `chatgpt_new_url`. Simulating the ⌘N shortcut needs Accessibility permission and is not part of phase 1.

## ChatGPT new chat (keyboard route)
The newer ChatGPT.app registers no new-chat link, so set `"chatgpt_new_keystroke": true` in the config. The button then opens the app, waits until it is frontmost, and presses ⌘N. macOS will ask for Accessibility permission for the process running the agent (Terminal while testing; `/usr/bin/python3` under launchd): System Settings → Privacy & Security → Accessibility. Personal Mac only.

## Chrome (new tab) and websites
The clock's third button sends `open_website` with the site name `site1`. By default `sites.site1` is `newtab`, which runs `open -a "Google Chrome" chrome://newtab/`, so Chrome comes forward on a fresh tab (set `"browser": "Brave Browser"` etc. in the config for another Chromium browser). To make it open one address instead: `python3 ~/deck-agent/deck_agent.py set-site site1 https://example.com`, and back with `set-site site1 newtab`; then restart the agent. Only `https://` addresses or `newtab` are accepted.

## Pocket Casts: long-press list of chosen podcasts (DORMANT: the clock no longer shows it since v44)
The clock app dropped this feature (2026-10-08) because the Mac Pocket Casts app cannot open a given show from outside: `open -a "Pocket Casts" <link>` only brings it forward, `pocket-casts://...` guesses were ignored, `pca.st` links go to the web player login and Safari hand-off fails. The agent code below still works and is harmless; the only usable route found is the web player (`set-option podcast_url 'https://play.pocketcasts.com/podcasts/{uuid}'` plus `podcast_open default`, after signing in at play.pocketcasts.com), which would need the clock page to offer the list again.
Short press on the clock's Pocket Casts button just opens the app. A long press shows the podcasts *you* chose; tapping one opens it in Pocket Casts on the docked Mac.
1. On the Dell (it holds the Pocket Casts login), list your subscriptions (read-only):
   ```
   cd ~/lenovo-spotify && set -a; . ~/work/clock-voice/env; set +a
   python3 tools/voice/list_subscriptions.py            # or: ... list_subscriptions.py news
   ```
2. For each show you want, on the Mac (the show id is the long code at the end of the line):
   ```
   python3 ~/deck-agent/deck_agent.py add-podcast <show id> "The News Agents"
   launchctl kickstart -k gui/$(id -u)/com.chris.deck-agent
   ```
   `remove-podcast <name>` takes one away (names are in `~/.config/deck-agent/config.json` under `podcasts`). The clock's list order is alphabetical by title.
3. **How a show is opened** depends on what your Mac's Pocket Casts app accepts. The agent keeps each show's id and builds the link from one template, `podcast_url` (default `https://pca.st/podcast/{uuid}`, Pocket Casts' share link), so changing it changes every show at once: `deck_agent.py set-option podcast_url 'pocket-casts://podcasts/{uuid}'` then restart the agent. Findings on the author's Mac (2026-10-08): `open -a "Pocket Casts" <pca.st link>` only brings the app forward; `open <pca.st link>` goes to the web player in the browser (wants a login at play.pocketcasts.com); the app registers the link type `pocket-casts://` (check yours with `deck_agent.py urlschemes "/Applications/Pocket Casts.app"`), but its routes are undocumented, so try a few by hand, e.g.:
   ```
   U=<a show id>; for u in "pocket-casts://podcasts/$U" "pocket-casts://podcast/$U" "pocket-casts://show/$U" "pocket-casts://discover/podcast/$U"; do echo "$u"; open "$u"; sleep 6; done
   ```
   and keep whichever makes the app show that podcast. If none does, the fallback that works is `set-option podcast_open default` (the web player in a browser tab after signing in at play.pocketcasts.com) or `podcast_url https://play.pocketcasts.com/podcasts/{uuid}`.
`set-option` also sets `browser`, `chatgpt_new_keystroke` and `podcast_url` (a template with `{uuid}`) without editing the file by hand.

## Terminal and SSH (long-press on the clock)
Short press on the clock's Terminal button = `open -a Terminal`. Long press (0.6 s) = open Terminal and `ssh` to a host you name here. Add one (user@host or user@host:port), then restart the agent:
```
python3 ~/deck-agent/deck_agent.py add-ssh alfred chris@alfred
launchctl kickstart -k gui/$(id -u)/com.chris.deck-agent
```
The clock sends only the target's *name* (`ssh_connect` + `alfred`); the agent writes `~/.config/deck-agent/ssh/<name>.command` (mode 700, just `exec ssh user@host`) and opens it in Terminal, so no Automation permission is needed. Names are `[a-z0-9_]`, users/hosts letters, digits and `. _ -` only (no leading dash, no spaces), so nothing from the clock or the config can add ssh options or shell syntax. With several hosts the clock shows a picker. Your ssh keys/passwords stay on the Mac; the first connection to a new host asks for the host key as usual. The state message now carries `ssh: [names]` so the clock knows what to offer.

## Naming the app button (the "open_alfred" action opens any app by bundle id)
`open_alfred` runs `open -b <alfred_bundle_id>`, so a Mac can point it at any app and give the button its own name, which the clock shows (`appLabel` in the signed state, v49): `python3 deck_agent.py set-option alfred_bundle_id com.tinyspeck.slackmacgap`, `set-option app_label Slack`, `enable open_alfred`, restart the agent. Find a bundle id with `osascript -e 'id of app "Slack"'`. `enable` / `disable <action>...` add or remove actions in the config without editing it.

## Gemini button and its long-press list (v49)
A Mac that has `open_gemini` but not `open_terminal` (the work Mac) shows **Gemini** in the Terminal slot. Tap = the Gemini page in the browser (`gemini_url`, default https://gemini.google.com/app; `set-option gemini_url <https address>`). Long press = the Mac's launchers (`add-launcher <key> <https address | App Name> [title]`, for example `add-launcher ai_studio https://aistudio.google.com/apps "AI Studio"` and `add-launcher notebook "Gemini Notebook" "Gemini Notebook"`); with one launcher the long press opens it straight away. Pages open in `browser` (default Google Chrome), apps by name with `open -a`. The clock sends only the key.

## Networks that block live connections (company proxies)
The agent normally holds a live (streaming) connection to ntfy for commands. Some company proxies hold the response back, so the agent can send its state but never hears a command (the clock then says "No answer from ..."). At start the agent checks this (it logs `live connection to ntfy works` or `... is blocked on this network; polling every 5 s instead`) and falls back to polling with ordinary requests every 5 s; commands then take up to about 5 s. Force it with `python3 deck_agent.py set-option poll_seconds 5` (2 to 60; ntfy.sh allows about one request every 5 s over time, so a 429 slows it down). The clock waits 12 s (was 6) for the answer since v49.

## Work Mac
Do not install until IT policy is checked. Use a separate `mac:"work"` config with a different `topic_prefix` and `secret`, and a short `actions` list (no `open_alfred`).

## Tests
`python3 tools/deck-agent/test_deck_agent.py` (canned `networksetup`/`ifconfig` output, fake ntfy server; runs on any OS).
