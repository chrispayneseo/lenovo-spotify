# Stream Deck page plan (clock → laptops)

Status: plan only, nothing built (2026-10-08).

## Goal
A touch "deck" page on the clock whose buttons trigger named actions on whichever MacBook (personal or work) is physically docked on the desk. Docked = connected by Ethernet, so the clock picks the target automatically.

## Constraints
- The clock's USB-A port is host-mode only, so it cannot act as a USB keyboard. Bluetooth is unconfirmed. Everything goes over the network.
- The clock is an unprivileged Android app; it must never get a path to a shell on a laptop.
- The work Mac may be under MDM / corporate policy. Check with IT before installing any agent on it. Nothing in this plan is installed on the work Mac without Chris's explicit go-ahead.

## Architecture (outbound-only relay)
```
clock app --publish action--> relay topic --subscribe--> Mac agent (personal)
                                          \--subscribe--> Mac agent (work)
Mac agents --publish heartbeat/state--> relay --subscribe--> clock app
```
- No inbound ports on either laptop; works across subnets/VLANs and VPNs.
- Relay options (pick one before building): reuse the existing Cloudflare Worker + D1 pattern from Alfred's ingress (see VOICE-PLAN.md), a private ntfy topic, or a small MQTT broker. Open question for Chris: which one, and whether Home Assistant is in use.
- One topic and one token per Mac. A personal token can never address the work Mac. Tokens live in the private config / each Mac's keychain, never in the repo.

## Mac agent (one small script per Mac)
- Subscribes to its own topic and runs only actions from a fixed whitelist, by name. No shell passthrough, no arguments beyond a validated enum/number.
- Initial whitelist: mic mute/unmute, Do Not Disturb / Focus on/off, lock screen, media keys (play/pause/next/prev), audio output switch, run a named macOS Shortcut (names listed in the agent's local config).
- Work Mac: reduced whitelist (mute, Focus, lock) unless Chris extends it.
- Runs as a LaunchAgent in the user session; logs actions locally.

### Dock detection (Ethernet = docked)
- Read-only; changes no network settings and leaves Wi-Fi on.
- Every ~5 s (and on network-change events via `scutil`/SystemConfiguration notifications) the agent computes `docked`:
  1. Enumerate hardware ports with `networksetup -listallhardwareports` and keep those whose device is an Ethernet type (not Wi-Fi, not VPN/utun, not Thunderbolt Bridge).
  2. A port counts as connected when `ifconfig <dev>` reports `status: active` and it has an IPv4 address.
  3. `docked = true` if at least one such port is connected. Optional stricter check: `route get default` uses that interface (off by default, so Wi-Fi still working does not affect the flag).
- Debounce: require the state to hold for 3 s before changing, so a cable wiggle does not flip the deck. Include `dockedSince` (epoch) in the payload.
- Heartbeat payload (every 15 s and on any change): `{mac:"personal|work", docked, dockedSince, locked, micMuted, focus, ts}`. Retained/last-value so the clock gets state at start-up. A Mac is treated as offline if no heartbeat for 45 s.

## Clock side
- New deck page: 4x2 grid of large buttons (about 190 px square at 800x480), appended as one more page dot after the existing pages. Use `touch-action: pan-y` handling like the other lists so swiping between pages keeps working.
- Target selection:
  - Exactly one Mac docked and online: target it, header shows its name ("Work", "Personal").
  - Both docked: show both with a toggle; default to the larger `dockedSince`.
  - None docked: buttons greyed out, header "No Mac docked". Spotify/clock features are unaffected.
- Button state from heartbeat (e.g. mic button red when `micMuted`). Optimistic press feedback, revert on timeout (3 s without an ack).
- Layout is JSON (labels, icons, action names, long-press action, optional folder). Shipped in the signed update channel (like manifest.json), so editing a button does not need a flash; the APK only ships the renderer. Unknown action names render disabled.
- Voice: "mute", "focus mode" etc. map to the same action names and use the same target logic. Spoken text is matched against the layout JSON, no free-form commands.

## Security
- Token per Mac, rotatable; relay topics not guessable; TLS only.
- Agent verifies a signed/ts-bound message (HMAC with its token, reject older than 30 s) to stop replay.
- Whitelist lives on the Mac, not the clock, so a compromised clock cannot add actions.
- Open ADB (5555) on the LAN is separate from this; do not put laptop tokens anywhere readable over ADB beyond the app's own storage.

## Phases
1. Decide relay (open question above). Build the personal-Mac agent: heartbeat with dock detection only, test by unplugging/plugging Ethernet and watching the state.
2. Clock deck page with static buttons wired to 2-3 actions (mic mute, Focus, lock), target logic, state display.
3. JSON layout over the update channel, long-press, folders.
4. Voice mapping.
5. Work Mac agent, only if policy allows, with the reduced whitelist.

## Tests
- Agent dock detection: unit tests with canned `networksetup`/`ifconfig` outputs (Ethernet up, down, Wi-Fi only, USB dock adapter, VPN present).
- Clock: extend apps/clock-ui tests with a fake heartbeat feed for the none/one/both docked cases.
- Manual: unplug/replug Ethernet on each Mac; confirm the clock switches target within about 10 s.

## Decisions (2026-10-08)
- Relay: ntfy (public ntfy.sh first; self-host if message limits bite). Every message carries an HMAC and timestamp; agents reject unsigned or older than 30 s. Heartbeats publish on change plus every few minutes to stay inside free-tier limits (check current numbers).
- First buttons: Spotify, Pocket Casts, Website, Claude new chat, ChatGPT new chat (3 slots free; candidates: mic mute, Focus, lock).
- Website button: the clock sends a name (`site1`); the URL lives in each agent's local config and only `https://` is opened.
- Claude and ChatGPT: desktop apps are installed. `open -a` launches them. New chat order of preference: (1) deep link if the app has a URL scheme (to be tested on the Mac), (2) open the app then simulate its new-chat shortcut (needs Accessibility permission; personal Mac only), (3) open the app only. Work Mac uses (3) or (1).
- Pocket Casts: confirm whether a Mac app exists for Chris; otherwise open the web player.

## Button set v1 (2026-10-08, all 8 slots)
1. Spotify  2. Pocket Casts (Mac app: `open -a "Pocket Casts"`)  3. Website (named URL)  4. Claude new chat  5. ChatGPT new chat
6. Terminal (`open -a Terminal`)  7. Mic mute (toggle, shows state from the heartbeat)  8. Alfred (personal Mac only)
- Per-Mac layout: the agent advertises which actions it supports in its heartbeat (`actions:[...]`); the clock greys out or hides buttons the docked Mac does not support. Alfred is simply not in the work Mac's whitelist.
- Open question: "Alfred" is assumed to be Chris's own Alfred assistant (github.com/chrispayneseo/alfred), not the macOS launcher app. Confirm what the button should open (a web UI URL, a local app, or a Terminal session).
- Next phase: long-press Terminal opens a sub-menu of SSH targets. Targets are named entries in the agent's local config (host, user, key via ssh-agent); the clock sends only the name. No free-form commands. Terminal control may need Automation permission, so test on the personal Mac first.
- Alfred is a local Mac app (personal Mac only). Open it by bundle id (`open -b <id>`) rather than by name, so it cannot collide with the macOS Alfred launcher. Bundle id to be read on the Mac with `osascript -e 'id of app "<name>"'` and put in the agent's local config.
- Alfred bundle id (personal Mac): `com.google.Chrome.app.bpidpiliogmdlgjlmhajbbkoenjkfdlh`. This is a Chrome-installed web app (PWA) shortcut, not a native app. `open -b <that id>` opens it in its own window. The id is per Chrome profile/install, so it is a per-Mac agent config value, not a repo constant.

## Status (2026-10-08)
- Phase 1 (Mac agent with dock detection): built, tested on the personal MacBook Air (all 8 actions, dock detection both ways).
- Phase 2 (clock page): built in clock app v40 (page, bridge, ntfy link, signing); tests pass on the desktop; not yet installed on the clock. Install: `bash tools/update/make_update.sh "..."` on the Dell, upload to the update repo, then run the `clock-command` output once.
- Next: phase 3 (layout JSON over the update channel, long-press sub-menus incl. SSH targets), phase 4 (voice mapping), phase 5 (work Mac, only if policy allows).
- Clock v41 (2026-10-08): real logos on four buttons, Terminal long-press = ssh to a named host (agent action `ssh_connect`, `add-ssh` helper, `ssh` list in the state message), picker for several hosts. Tests: apps/clock-ui/tests/test_deck.py, tools/deck-agent/test_deck_agent.py.
- Clock v42 (2026-10-08): deck page second after the clock, stays put (no idle return) and is restored after a restart, header with time and weather.
- Clock v43 (2026-10-08): the Website button is now Chrome (new tab); agent `set-site` helper; ChatGPT new chat confirmed working with the keystroke option.
- Clock v43 (in progress, NOT published): also the Pocket Casts long-press podcast list and jump-to-Now-Playing from the deck, returning to the deck afterwards.

## Hardware buttons (+ / -): findings, 2026-10-08 (parked; nothing changed on the clock)
- They are not Android input keys: `getevent` shows nothing when they are pressed. The only input devices are `mtk-pmic-keys` (reports KEY_POWER and KEY_VOLUMEDOWN, not connected to these buttons as far as we can tell) and `mtk-tpd` (touchscreen).
- The buttons are GPIO pins owned by the stock OEM app `com.google.android.things.sparrow.oem` (v2.1, /oem/app, pid-owner of `VolumeObserver` / `DebounceGpio` log lines). Both buttons log the same lines (`Volume listener notified with value: DOWN` on press, `UP` on release), so + and - cannot be told apart from the log.
- They currently do nothing visible: `settings get system volume_music_speaker` / `volume_music` do not change when either is pressed.
- The stock app is the clock's hardware layer (permissions: peripheral I/O, audio device drivers, sensor drivers, screen settings, Bluetooth, audio effects). Do NOT disable it: it very likely provides the mic, speaker path and auto-brightness. Its APK is not readable from the adb shell.
- Options if revisited: (A) one logical button by reading the stock app's log lines from our app (needs `pm grant com.chris.hello android.permission.READ_LOGS` once; gives press/release timing only, so tap / double-tap / hold gestures but no + vs -); (B) separate + and - would need the stock app patched to announce direction (oem partition flash, explicit yes needed) or another way to share the pins; first step would be read-only inspection of the APK from the oem_a dump (strings for volume/gpio/broadcast names).
- Vol+ at power-up is the boot-mode button (fastboot/BootROM); holding it while connecting power changes the boot mode.
- Clock v43 (in progress, NOT published): also a pull-down control panel (brightness override with Auto, volume, wake word, Wi-Fi name/signal, day/night + night colour, docked Mac mic, log view, check updates). Tests: apps/clock-ui/tests/test_panel.py.
- Clock v44 (unpublished, 2026-10-08): removed the Pocket Casts long press and podcast list from the page (the Mac app cannot open a given show from a link; web-player fallback not wanted). Agent-side podcast support stays dormant. Controls panel confirmed good on the device: brightness override works well.
