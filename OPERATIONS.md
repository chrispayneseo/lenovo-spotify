# Operating the clock without USB (state of 2026-10-07)

## What is installed
- system_a = two-package image (sha b691f10f…f4a0): clock app `com.chris.hello` in /system/app (normal app), privileged installer `com.chris.updater` in /system/priv-app (never updated itself), ADB over Wi-Fi (`/adb_keys` = the Dell's ~/.android/adbkey.pub, `/system/etc/init/clock-adb.rc`). update_engine stays disabled.
- oem_a = stock minus `com.google.android.apps.mediashell` (sha 33055991…2f1d). That app crash-looped every ~2 s and its Crashpad dumps filled /data (4.7 GB), which is what made the clock fail to boot after a day or two.
- userdata = clean restore of the Phase 2 original, then normal use.

## Updating the app (no USB)
1. Bump `versionCode`/`versionName` in apps/clock/AndroidManifest.xml (the installer only installs a HIGHER versionCode, and never one it rolled back).
2. On the Dell: `bash tools/update/make_update.sh "notes"`; upload `app-N.apk`, then `manifest.sig`, then `manifest.json` to github.com/chrispayneseo/spotify-lonovo.
3. On the clock: log view -> "check update" (or wait: it checks 2 min after boot and every 6 h). The header should say `updater OK, vN data-update`.
- Safety net: if the new version does not report healthy within ~15 min (the app confirms after 90 s of a responsive page), the installer uninstalls the update and blocks that version.

## Looking inside (ADB over Wi-Fi)
The clock's address is on the router's device list / in the log view (`sysdiag net:` line); it was 192.168.0.15 (DHCP may change it).
- `adb connect <ip>:5555`, then `adb devices` must show `device`.
- Health: `adb shell df -h /data` (should stay ~4.6 GB free), `adb logcat -d -b crash | tail -30` (should be empty), `adb shell uptime`, `adb logcat -d '*:E' | tail -40`.
- `adb install -r app.apk` also works (shell user), `adb shell pm list packages`.
- `adbd` is the unprivileged shell user (ro.debuggable=0): no root, cannot read other apps' data. `pm disable`/`pm uninstall` on system packages are still writes under the safety rules (typed yes).

## Updater gotcha: do not power-cycle right after an update installs
The installer's watchdog (UpdateWork.java) rolls an update back if it has not reported "healthy" within 15 minutes of installing, measured in wall-clock time. If the clock is off for a long time right after an update installs (flashing over USB, a power cut), the first check after the next boot sees the deadline passed, rolls the update back and BLOCKS that version number (seen 2026-10-07: v24 installed, then a 20+ minute flash session, `rolling back: v24 never reported healthy`). A rollback uninstalls the whole update, so the clock falls back to the system copy (v18), not to the previous update. Recovery needs no flash: publish a higher versionCode (v25). Habit: after an update installs, leave the clock powered for a few minutes until the log view shows it healthy before any flash or reboot. Check what the updater did: `adb logcat -d -s ClockUpdater | tail`. A proper fix (count boots/uptime instead of wall time) is an updater v3 and so needs a system_a write; fold it into the next flash.

## Which slot is it booting? (the "Google setup page / mediashell" trap)
Check with `fastboot getvar all | grep -E "current-slot|slot-successful|slot-retry-count|slot-unbootable"` (Vol+ while adding power; read-only). We run on **slot A**; slot B is the stock system (oem_b still has mediashell and the Google "get the Google Home app" setup page, no ADB keys, no clock-adb.rc). If `current-slot: b`, the bootloader gave up on A because it was never marked successful (retry-count a=0, unbootable a=yes). Cause (2026-10-07): update_engine, which marks the running slot successful ~45 s after it starts, was disabled by us. Fix in system_a: `/system/etc/init/clock-slot.rc` (scripts/stage_slot_mark.sh) starts update_engine after boot_completed and a `clock_ue_timer` service stops it again after 150 s. Verify on the clock: `adb shell getprop init.svc.update_engine` is `running` for ~2.5 min after boot and `stopped` after. To get back to A: `fastboot set_active a` (a write: typed yes; undo `fastboot set_active b`). Writes to oem_a/system_a do nothing while the clock boots slot B.

## Focus timer (v30, 2026-10-07)
A silent countdown timer on its own page (swipe order: Clock, Now playing, Lyrics while playing, **Focus**, Weather). Tap a preset (2, 5, 10, 15, 20, 30, 45 or 60 minutes) to start; the ring drains and the time shows large with Pause/Resume and Stop. While it runs, a chip under the date on the clock page shows the time left ("Focus 14:08", "Focus paused 14:08"); tapping the chip opens the Focus page.
- **Finish (silent):** the clock moves to the Focus page by itself, shows "Time is up" with **Again, N min** and **Done**, and at night brings the backlight up so you can see it (the low night backlight returns when you tap Again/Done/Stop, or after 10 minutes if nobody comes). Done also returns to the clock page. The idle return to the clock page is held back while the finished screen is up.
- **Restarts and updates:** the state is saved through the shell (`Android.focusSave/focusLoad`, SharedPreferences "focus") and restored: a timer in progress keeps counting, one that ended while the clock was off shows the finished screen (for up to 10 minutes), a paused one stays paused. A power cut with a wrong clock can of course misreport the remaining time.
- No custom time, no tally, no Spotify and no sound, by decision. Presets are the list `PRESETS` in `index.html`.
- Preview states: `?page=focus&focus=run&fleft=848&ftotal=20` (also `pause`, `done`); tests in `apps/clock-ui/tests/test_pages.py`.

## Clock faces (v28, 2026-10-07)
Three faces: **flip** (default), **light** (very large thin numerals, no tiles) and **ring** (digits inside a ring that fills once a minute). Each follows day and night (night = dark, backlight turned down as before). The date, the weather strip, the rain alert and the lyrics rule are the same on every face; Light's numerals start below the rain drops.
- **Change the face:** long-press the clock for about a second (anywhere on the clock page except the date, which keeps its own 1.5 s speaker-test press). It cycles flip, light, ring. A swipe or a short tap does nothing. The choice is kept across restarts.
- **When night starts (v29):** at sunset each day and until sunrise, using the sunrise and sunset fetched with the weather (a copy up to 36 hours old is trusted; sunset moves by a couple of minutes a day). Without recent sun times (no location set, or offline for a day and a half) it falls back to the fixed 20:00 to 07:00. The low night backlight (`nightBrightness` in the config) follows the same switch.
- **Night colour:** white (default) or amber, set from the Dell: `adb shell am broadcast -n com.chris.hello/.FaceReceiver --es night amber` (or `white`). The same command can set the face: `--es face ring`. Either extra may be left out. Amber changes the clock, weather and timer pages at night, not the Spotify pages (they take their colours from the album art).
- Code: `index.html` (`#lt`, `#rg`, `__face`, long-press handler), `FaceReceiver.java` (DUMP-protected), `MainActivity` (`face()`, `setFace()`, `nightTint()`, `pokeFace()`). Previews: `face-*` in `apps/clock-ui/preview/`; tests in `apps/clock-ui/tests/test_pages.py`.
- Known unknown: the Light face asks for Roboto Light; if the clock lacks that weight it falls back to the regular weight (still works, looks heavier).

## Up next and the lyrics rule (v26, 2026-10-07)
- **Up next box:** in the last 10 seconds of a song a see-through box at the bottom of the cover shows the next song (cover, name, artist) with a countdown line. Only when a next song exists and differs from the current one; stays on pause; goes on seek back, skip or an empty queue.
- **Queue button** (list icon next to the device button, hidden when the queue is empty) opens a scrollable sheet with what Spotify returns (about 20 songs; the album name is shown on the right, since Spotify does not say whether a song came from your queue or a playlist). The clock asks Spotify for the queue when a song starts, about 15 s before it ends, and when the sheet opens (`Spotify.queue()`, `MainActivity.fetchQueue`, page hook `window.__queue`).
- **Lyrics page** exists only while a song is playing and for 1 minute after a pause; with nothing loaded it goes at once. The dots follow (4 while it exists, 3 otherwise) and swiping skips it.
- **If the queue button never appears while music plays:** `adb logcat -d | grep -i "queue"` shows the reason (a `queue HTTP 401/403` would mean the stored Spotify token lacks a playback-state permission; `rate limited` means Spotify throttled the clock).
- **Tests:** `python3 apps/clock-ui/tests/test_pages.py` (page logic with a fake clock and bridge); `apps/clock/tests/SpotifyQueueTest.java` (queue parsing, see the header of that file for the javac line).

## Weather (v23, extended in v27, 2026-10-07)
Open-Meteo (no key). Refresh every 15 min (every 5 while rain is coming or falling), retry after 2 min. **Clock page strip:** temperature and icon top right, condition and H/L top left. **Rain alert (v27):** when rain starts within the hour with a chance of 50% or more, or is falling, the icon becomes a small cloud with drops falling from its base down to the top of the flip tiles, and the top left reads "Rain in 25 minutes / Heavy at 4 pm · 90%" (or "Raining now / Easing around 3 am"); counted down on the clock between fetches, and dropped if the forecast is older than 30 minutes. Heavy is 2.5 mm/h or more, Moderate 0.5 or more, else Light. Rain timing uses Open-Meteo's 15-minute rain amounts, or the hourly amounts if those are missing. **Weather page (last dot):** now, feels-like and wind, the next 12 hours (rain-chance bars and temperature line), sunrise and sunset, and a 7-day strip. Everything is hidden when the data is older than 3 h. Fetch and rain logic are in `Weather.java` (`parse`, `rain`), the page asks `Android.weather()` and gets pushes through `window.__weather`.
`adb shell am broadcast -n com.chris.hello/.WeatherReceiver --es lat <lat> --es lon <lon> --es name <label>` (coordinates are rounded to 2 decimals; change town the same way). After any rollback or app-data reset the location is gone: send the broadcast again. Check: the log view shows a `WEATHER ok <label>` / `no location set` / `failed: ...` line. Previews: `python3 apps/clock-ui/preview.py` (mock data; `?wx=none` for the empty state, `?rain=soon` or `?rain=now` for the alert). Tests: `apps/clock-ui/tests/test_pages.py` and `apps/clock/tests/WeatherParseTest.java`.

## Voice to Alfred (v31, 2026-10-07)
- Mic button (bottom right of the clock page): speak, pause for a second and a bit, the clock shows "thinking", then "I heard ..." with a 4 second bar; it sends itself unless you tap anywhere (cancel) (no Send now button; removed in v32 at Chris's request). Then "sent to Alfred". Max 15 s per phrase; 8 s of silence gives "I did not hear anything".
- Needs the Dell service (tools/voice/README.md) and the address set once over ADB (`VoiceReceiver`, stored only on the clock). Without it the mic says "Voice is not set up yet"; with the Dell off it says "The Dell is not reachable"; a wrong secret says "The Dell refused the token".
- Privacy: audio goes only to a private home-network address while you are listening (the app refuses anything else), is transcribed in memory on the Dell and dropped. Only the confirmed text is filed, in Alfred's inbox, where Alfred still asks before acting. The old on-clock Vosk code (Voice.java) is kept for the wake word and is not used by the button.
- Tests: `python3 tools/voice/test_service.py`, `python3 apps/clock-ui/tests/test_pages.py`, `apps/clock/tests/VoiceTest.java` (header has the javac line).

## If it ever sticks on the logo again
1. Pull the power; do not retry. 2. Read /data over BootROM (`mtk r userdata …`, ~25 min), replay the journal on a copy (`e2fsck -fp`), mount read-only, look at system/dropbox, tombstones and `du -xsh data/*`. 3. Restores: see RESTORE.md.

## Known loose ends
- com.chris.updater defines com.chris.updater.CONTROL but does not request it (v1 in system_a); the clock app works around it (v20+). Fixed in apps/updater v2 (uses-permission added). To put it on the clock: on the Dell `bash apps/updater/build.sh && bash scripts/stage_updater_fix.sh`, then `mtk w system_a ~/work/stage_updfix/system_a.updfix.bin` (typed yes; undo `mtk w system_a ~/work/stage_slot/system_a.slot.bin`).
- AdbRelay (port 5556) was removed in v24; its LAN helpers moved to Net.java (still used by the read-only DiagServer page on :5557).
- com.google.assistant.core/launcher still retry for the removed Cast app every 5 s (harmless, ~0.3% CPU) and add an "Assistant Core" entry to the Home chooser; `adb shell pm disable-user --user 0 <pkg>` would silence them (needs a typed yes).
- Voice dictation: the microphone permission is granted; the speech model is fetched on first use; accuracy of the small Vosk model is poor, plan is Whisper on the Dell (see MAINTENANCE.md/VOICE-PLAN.md).
