# apps/clock — the clock's shell app (package com.chris.hello, v3)

Thin native shell around `apps/clock-ui/index.html` (copied into the APK as an asset by `build.sh`).

- **MainActivity**: full-screen WebView, keep-screen-on, HOME + IOT_LAUNCHER filters, back key ignored.
- **Wi-Fi**: joins `wifi.ssid/psk` from the baked config (WifiManager, re-tried every 30 s while offline).
- **Spotify**: refresh-token (PKCE, no secret) → polls `/me/player` (3 s playing / 8 s idle), commands (play, pause, next, previous, volume, transfer), device list, cover as a data: URL, lyrics from LRCLIB. A rotated refresh token is stored in the app's private prefs.
- **Bridge** (`window.Android`): `isNative, tz, setNight, cmd, volume, transfer, refreshDevices`. The shell calls back `window.__state/__art/__lyrics/__devices`.
- **Brightness**: day = platform auto-brightness, night = fixed `nightBrightness` (config; 0 = leave auto).
- **Timezone**: `timezone` from config is applied in the page (Intl), not system-wide.

## Build (on the Dell; secrets stay there)
```
sudo apt install -y aapt dalvik-exchange apksigner zipalign android-sdk-platform-23 default-jdk-headless
python3 apps/clock/make_config.py --ssid 'WIFI NAME' --psk 'WIFI PASSWORD'   # writes ~/work/clock-private/config.json (chmod 600)
apps/clock/build.sh                                                           # -> apps/clock/build/clock.apk (contains the secrets!)
bash scripts/stage_clock.sh                                                   # -> ~/work/stage_clock/oem_a.modified.bin (no device access)
```
`NO_CONFIG=1 apps/clock/build.sh` builds a secret-free APK. **Never commit or share a built APK or the config.**

`native_test.py` drives the page with a fake bridge in headless Chromium (no device, no network).

## Speaker (v6)
`Speaker.java` runs the bundled librespot (assets/librespot, from `apps/speaker/build_patched_librespot.sh`, a musl-syscall-patched static ARMv7 build that Android 8.1's seccomp filter accepts) with the pipe backend and plays its PCM through AudioTrack; `ConnectProxy.java` gives it DNS through the platform. Login = cached credentials baked into the private config (`make_config.py --librespot-credentials`, from a one-off `--enable-oauth` run, see apps/speaker/README.md). The clock then shows up as "Clock" in Spotify's device list.

## Stream Deck page (v40, 2026-10-08; v41 adds logos + SSH; v42 order, stay-put, header; v43 Chrome button, podcast list, jump to Now Playing from the deck)
Page 5 (after weather; only exists once a Mac is set up): 8 buttons that act on the Mac that is docked on Ethernet. Plan and decisions: `DECK-PLAN.md`. The Mac side is `tools/deck-agent`.
- `Deck.java` streams each Mac's signed state from ntfy (outbound HTTPS only) and posts signed commands; `DeckCrypto.java` signs/verifies exactly like the Python agent (HMAC-SHA256 over sorted-key canonical JSON). `DeckReceiver` stores the per-Mac topic prefix + secret from adb's shell only (DUMP permission); nothing secret is in the source or the log.
- The page picks the target (the docked, recently-heard Mac; if both are docked, the one docked latest, with a picker), greys out actions that Mac does not list, sends only named actions (`open_website` carries the site *name*, `site1`) and shows acks/timeouts. A Mac silent for 35 minutes counts as offline.
- v41: Spotify, Pocket Casts, Claude and ChatGPT show their real logos, inline in the page (Simple Icons paths for the first three, the Lobe Icons OpenAI mark for ChatGPT; nothing is fetched at run time). Brand colours by day; at night the logos use the page's text colour so the night/amber looks stay calm. Terminal: short press opens it, long press (0.6 s) sends `ssh_connect` + a host *name* from the Mac agent's `ssh` list (one host: straight away; several: a picker). The brand marks belong to their owners; this is a private display.
- v42: the deck is the **second** page, right after the clock (swipe order: clock, deck, now playing, lyrics, focus, weather; the logical page numbers did not change, `ORDER` in the page decides). It is exempt from the 60 s return-to-clock, and the shell remembers it (`Android.lastPage/setLastPage`, SharedPreferences `deck`) so a restart or an update opens on the deck again; the other pages still drift back to the clock. The header shows the time (the clock's own timezone logic) and the weather (icon, temperature, conditions; hidden when the data is older than 3 hours, as on the clock page) on the right, the Mac name and dock status on the left, and the two-Mac picker between them.
- v43: the third button is **Chrome** (Chrome logo): it opens Chrome on a new tab. The action name is still `open_website` and the agent decides what it does (`sites.site1` = `newtab`, or an https address set with `deck_agent.py set-site`).
- v43 (not published yet): long-press Pocket Casts shows the podcasts chosen on the Mac (agent action `open_podcast`, names + titles in the signed state message; same picker as the SSH hosts, scrolls when long). Music starting (Spotify, a podcast on the clock, or Pocket Casts playing in another app) jumps to Now Playing from the clock *or the deck*; when the player pages go away, or after the idle minute, the clock returns to where you last rested (the deck if you were on it), never to the clock by itself. The remembered page follows the same rule.
- v43 (not published yet): **control panel**. Pull down from the top edge (first 36 px; a quick flick or about 90 px) on any page; close with swipe-up, a tap outside, the handle, or 25 s idle. Tools:
  - Brightness slider + Auto: a manual *window* brightness (0.02 - 1, finer steps when dim) that wins over the day auto-brightness and the night level (`Android.setBrightness`, `brightnessOverride` in MainActivity; no system-settings permission needed). It ends by itself at the next sunrise/sunset (the page's own day/night rule) or after an hour with no touch anywhere, whichever comes first.
  - Volume slider: the same volume as the Now Playing slider (Spotify device volume), disabled with a note when what is playing has no volume control.
  - Wake word on/off, Day/Night toggle (forces the other look; a second tap returns to automatic; ends under the same two rules as the brightness override), Night colour (white/amber, kept via `Android.setNightTint`), the docked Mac's mic mute (greyed out with no docked Mac), Log (opens the log view), Updates (asks the shell to check now and shows the updater's status line).
  - Wi-Fi line: network name and signal bars (`Android.wifi()`; the name falls back to the configured SSID because Android 8.1 hides it without location permission).
  - Not in it (asked for later maybe): screen off, focus 25, play-on, restart app, face switcher, IP/version line.
- v44 (not published yet): the Pocket Casts long press and its podcast list are **removed from the page** (the Pocket Casts button is a plain "open the app" again). Reason: the Mac Pocket Casts app has no way to open one show from a link (it registers `pocket-casts://` but ignores show routes; `pca.st` links only reach the web player's login; Safari hand-off does not work), so the feature could not be made to work. The Mac agent keeps the dormant `open_podcast` action and `add-podcast` tools (see tools/deck-agent/README.md) in case a route turns up. Terminal's long press (SSH hosts) is unchanged.
- Set a Mac up: run `deck_agent.py clock-command` on it, run the printed adb command from the Dell. Log view: the `DECK ...` line shows connection state per Mac.
- Tests: `python3 apps/clock-ui/tests/test_deck.py [--shots]` (page, fake bridge); `DeckCryptoTest.java` (signatures equal Python's) and `DeckTest.java` (stream, verify, send against a local fake relay; needs `json.jar` and stubs of the few Android classes, commands in each file's header, with `-sourcepath` pointing at stubs for `Context`, `SharedPreferences`, `Intent`, `BroadcastReceiver`, `Log`).
- Not verified on the device: the real ntfy.sh stream (`since=latest`), Wi-Fi/TLS behaviour on Android 8.1, and everything that needs a built APK (the Java was compiled against stubs here, not the Android SDK; MainActivity edits are three small hooks that mirror the weather ones).

## Not verified
Everything that needs the device or the internet: Wi-Fi join, TLS on Android 8.1, Spotify calls from the app, LRCLIB, WebView 87 performance, auto-brightness interplay. The Java compiles and the page logic is exercised with the fake bridge only.
