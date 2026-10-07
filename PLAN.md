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

## Next version (decisions of 2026-10-07)
Scope page with mock-ups: https://claude.ai/artifact/6vG5WoyZWxsT16ZXxDMw4t. Every item ships as an app update (no flash). Suggested order and rough effort: 1 lyrics rule (2 h), 2 weather page + rain (½-¾ day), 3 faces (1-1½ days), 4 focus timer (¾ day), 5 voice to Alfred (about 2 days across clock, Dell and Alfred).
- **Page order:** Clock, Now playing, Lyrics (only while music plays), Focus, Weather (last dot). The lyrics page and its dot exist only during playback; on stop it moves to Now playing. Open: 30 s grace after a pause?
- **Weather page:** the 5-day list is replaced by the next 12 hours (rain-chance bars + temperature line) and sunrise/sunset. **Rain alert** = a small animation on the clock page when rain is within the hour (>= 50%) or falling; options A faint rain across the screen, B small cloud in the corner, C rain plus "Rain in 25 minutes" text (open: which). Measure CPU with it running.
- **Faces:** the flip clock plus Light and Ring, every face with a day and a night version (night: white or amber, open). Long-press the clock to switch.
- **Focus timer:** presets 2, 5, 10, 15, 20, 30, 45, 60 min; silent (screen only); no Spotify; no alarm clock; ring and countdown; chip on the clock page; "Again" on finish. Open: Custom time? keep the small today tally (minutes and finished timers since midnight)?
- **Voice to Alfred:** Whisper on the Dell. Clock sends audio over the home network only while the mic is held; a small Dell service (LAN only, shared secret) transcribes (faster-whisper or whisper.cpp), deletes the audio, and hands the text to Alfred's Capture -> Inbox with a "clock" source (patch for Alfred written by Claude, applied by Chris). Clock shows "I heard ..." and sends after 4 s unless cancelled (open: style A review-then-send or B). If the Dell is off the mic says so. Needs the Dell's CPU/RAM (`lscpu`, `free -h`) to pick the model. Privacy rule becomes "audio never leaves the home network".
- **Other ideas, unscoped:** sleep timer for Spotify, next calendar event, ambient/night scheduling, screensaver/art mode, now-playing layouts.
