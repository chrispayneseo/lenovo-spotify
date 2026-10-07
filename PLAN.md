# Clock Display: plan and backlog

Last updated 2026-10-07. Phase history and gates are in CLAUDE.md (phases 1-5 are done); how-to and recovery are in OPERATIONS.md, RESTORE.md and MAINTENANCE.md; the dated record is LOG.md. This file is the forward look.

## Where things stand
- **Hardware/OS:** Lenovo Smart Clock Gen 1, stock Android Things 8.1, AVB unlocked, running **slot A** (marked successful, so the bootloader no longer falls back to the stock slot B).
- **Clock app:** `com.chris.hello` v25 (9.1.2-tidy): flip clock, now playing with album-art theming, synced lyrics, device picker, push-to-talk mic, **weather** (strip on the clock page, page 4 on the last dot), Spotify Connect speaker (librespot), Wi-Fi join.
- **Installer:** `com.chris.updater` v2 in `/system/priv-app`; installs signed updates from github.com/chrispayneseo/spotify-lonovo with a 15-minute health watchdog and rollback.
- **Access without USB:** ADB over Wi-Fi (`adb connect 192.168.0.15:5555`), a read-only status page on :5557, the log view on the clock (hold the page dots).
- **Flash partitions now:** `system_a` a153a99a…6ca13 (clock app v18 copy, updater v2, ADB files, `clock-slot.rc`), `oem_a` fe646008…7afd (no mediashell/assistant), `vbmeta_a` patched. Undo chain in RESTORE.md.

## Open items (in order)
| # | Item | Who | Notes |
|---|------|-----|-------|
| 1 | Confirm the updater holds `CONTROL` | Chris | `adb shell dumpsys package com.chris.updater \| grep -E "versionCode\|com.chris.updater.CONTROL"`: expect versionCode 2, permission granted. Read-only. |
| 2 | Stability watch | Chris | After a few days: `fastboot getvar all \| grep -E "current-slot\|slot-successful"` (Vol+ while adding power). Want slot A current and successful. |
| 3 | Back up `~/work/clock-private/update_key.pem` | Chris | Off the Dell. Losing it means no more signed updates and a USB flash to install a new key. Never commit it. |
| 4 | Wi-Fi password rotation | Decision needed | Today a changed password strands the clock (needs a USB flash). Safe design: a DUMP-protected `adb` broadcast that stores new credentials and keeps the old network as a fallback, built into v26. Ask: same SSID or a new one? |
| 5 | Updater v3 | Claude (needs a `system_a` write) | The watchdog counts wall-clock time, so a long power-off after an update installs triggers a rollback (seen with v24). Count boots/uptime instead. Bundle with the next flash. |
| 6 | Weather tweaks | Chris to look | Text size, spacing and night look at real distance. Easy in v26. |
| 7 | Voice | Later | Vosk accuracy is poor; plan in apps/clock/VOICE-PLAN.md (Whisper on the Dell, hand-off to Alfred Inbox). Mic permission is already granted. |

## Habits that avoid known traps
- After an update installs, leave the clock powered a few minutes (until the log view shows healthy) before any reboot or flash.
- After any rollback or app-data reset, re-send the weather location (`adb shell am broadcast -n com.chris.hello/.WeatherReceiver --es lat .. --es lon .. --es name ..`).
- After writing slot A partitions, confirm `current-slot a` before debugging anything else.
- Every device write: the exact command, what changes, the undo and its backup are stated first, and Chris types "yes" followed by that command. Protected partitions (nvram, proinfo, seccfg, preloader, lk) are never touched.

## Build status
- **Step 1 (lyrics rule + up next): v26, published and confirmed working on the clock (2026-10-07).**
- **Step 2 (weather page + 7-day strip + rain alert): built as v27 (9.3.0-weather2) on 2026-10-07, not yet published.** Checked off the clock: parsing and rain logic (20 checks), page logic (38 checks), build, previews. Not yet checked: the live Open-Meteo request with the new parameters, and how the rain animation behaves on the clock's graphics.
- **Step 2 is published and working? (confirm).** **Step 3 (faces): built as v28 (9.4.0-faces) on 2026-10-07, not yet published.** Light and Ring next to the flip clock, each with a day and a night version; long-press the clock to cycle; night colour white (default) or amber, set over adb for now. Checked off the clock: page tests (all passing), build, previews. Not yet checked: how the faces look on the real screen (Roboto Light, ring animation cost).
- **Night at sunset (added 2026-10-07, v29):** the dark look, and the low night backlight, now start at sunset and end at sunrise instead of at a fixed 20:00 / 07:00, using the weather's sun times; fixed hours remain as the fallback. Open: in winter sunset is about 16:00, so the backlight drops that early; say if the backlight should wait until a fixed hour instead.
- Next: step 4, the focus timer.

## Next version (decisions of 2026-10-07, updated)
Scope page with mock-ups: https://claude.ai/artifact/6vG5WoyZWxsT16ZXxDMw4t. Every item ships as an app update (no flash). Order and rough effort: 1 lyrics rule (2 h), 2 weather page + rain (3/4-1 day), 3 faces (1-1.5 days), 4 focus timer (1/2-3/4 day), 5 voice to Alfred with the mic button (about 2 days across clock, Dell and Alfred), 6 wake word as a setting that starts off (1-1.5 days more plus a test week).
- **Page order:** Clock, Now playing, Lyrics (only while music plays), Focus, Weather (last dot). The lyrics page and its dot exist only during playback; after a pause it stays 1 minute, then goes (to Now playing).
- **Weather page:** next 12 hours (rain-chance bars + temperature line), sunrise/sunset, and a 7-day strip in the gap above the dots (fetch 8 days). **Rain:** option B: small cloud in the top corner (drawn fully inside its icon box so the top is not clipped), drops start right at the cloud's base, are evenly spaced in time so there is no gap, fade in and out, and are gone by the top of the flip tiles (y = 92); top-left text "Rain in 25 minutes / Heavy at 4 pm - 90%" (or "Raining now / easing around ..."), shown only when rain is within the hour (>= 50%) or falling. Needs 15-minute and hourly precipitation amounts added to the Open-Meteo request ("heavy" about 2.5 mm/h or more). Measure CPU with the animation running.
- **Faces:** the flip clock plus Light and Ring, each with a day and a night version (night colour white or amber: open). Long-press the clock to switch (decided).
- **Focus timer:** presets 2, 5, 10, 15, 20, 30, 45, 60 min; silent; no Spotify, no alarm clock, no today tally; ring and countdown; chip on the clock page; finished screen "Time is up" with Again and Done. No Custom time unless asked.
- **Voice to Alfred:** Whisper on the Dell; clock sends audio over the home network only while listening; a small LAN-only Dell service (shared secret) transcribes (faster-whisper or whisper.cpp), deletes the audio, hands the text to Alfred's Capture -> Inbox with a "clock" source (patch written by Claude, applied by Chris); "I heard ..." review then send after 4 s (style A, decided). The Dell is on all day; if it is ever off the mic says so. Still wanted: `lscpu` / `free -h` from the Dell to pick the model. Privacy rule: audio never leaves the home network.
- **Wake word (phase 2):** "Alfred" (chosen; accept "Hey Alfred" too and be stricter on the bare word, tune from the trigger log), detected on the clock with the existing Vosk limited to that phrase, audio checked in memory and discarded; then record until silence (max 15 s) and send as above. Limits to test: weak mic at distance, the clock's own music leaking into the mic (start with wake word only when no music is playing), RAM/CPU/heat of an always-loaded model, false triggers (log every trigger over a test week), visible listening indicator and the clock's mic switch if it has one. Ship it as a setting that starts off; the mic button stays as the fallback.
- **Up next on the Spotify screen (chosen 2026-10-07):** last 10 seconds of a song: a see-through box at the bottom of the album cover with "Up next", song and artist, the next cover on the left and a thin countdown line (option B). A queue button next to the device button opens a sheet (option C) listing what Spotify returns, scrollable by touch (about 20 songs in my experience, to be confirmed on the clock; about five rows show at a time; swiping the list must not swipe the page). View-only at first. Queue button hidden when the queue is empty (assumed). Data: Spotify's queue request (the permissions the clock holds cover it; not yet tried on the device); asked at song start, about 15 s before the end, and when the list opens. Box rules: only when <= 10 s remain and the next song differs (not repeat-one); stays on pause; gone on seek back, skip or empty queue. About 1/2-3/4 day, low to medium risk. Scope page: https://claude.ai/artifact/BGrFtQ8o7tGPMmkiiT3siS (copy in docs/up-next-scope.html). Natural to build with the lyrics rule, since both change the now-playing page.
- **Other ideas, unscoped:** sleep timer for Spotify, next calendar event, ambient/night scheduling, screensaver/art mode, now-playing layouts.
