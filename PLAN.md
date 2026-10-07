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

## Next version: ideas to scope (not decided)
Chosen for scoping on 2026-10-07: **focus timer, voice to Alfred, weather extras, design refresh** (scope page above; order suggested: design refresh and weather extras, then focus timer, then voice to Alfred). The rest are unscoped candidates.
- **Focus timer** (chosen for scoping 2026-10-07; no alarm clock wanted): presets Focus 25 / Short break 5 / Long break 15 / Deep work 50 / Quick 10 / Custom, a ring and countdown, a chip on the clock page, soft chime, optional focus playlist, voice start, today's tally. About 1 day, low risk. Scope page: https://claude.ai/artifact/6vG5WoyZWxsT16ZXxDMw4t
- **Sleep timer for Spotify:** stop playback after N minutes, from the now-playing page or by voice.
- **Voice to Alfred:** push-to-talk goes to Alfred's inbox and the reply shows on screen (VOICE-PLAN.md).
- **Next calendar event:** one line on the clock page. Needs a read-only calendar feed handed to the clock; no Google sign-in on the device.
- **Ambient/night behaviour:** schedule-based dimming, a quieter night face, wake on touch.
- **Weather extras:** hourly rain graph, sunrise/sunset, rain alert.
- **Screensaver/art mode:** slow album-art or photo drift when idle with music playing.
- **Design refresh:** new flip-clock themes, the now-playing layouts, accent colours.
