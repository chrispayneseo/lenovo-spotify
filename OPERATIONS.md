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

## If it ever sticks on the logo again
1. Pull the power; do not retry. 2. Read /data over BootROM (`mtk r userdata …`, ~25 min), replay the journal on a copy (`e2fsck -fp`), mount read-only, look at system/dropbox, tombstones and `du -xsh data/*`. 3. Restores: see RESTORE.md.

## Known loose ends
- com.chris.updater defines com.chris.updater.CONTROL but does not request it (v1 in system_a); the clock app works around it (v20+). Fix with `<uses-permission android:name="com.chris.updater.CONTROL"/>` in apps/updater at the next system image (already in the source).
- AdbRelay (port 5556) in the app is redundant now that port 5555 is reachable directly; remove in a later update.
- com.google.assistant.core/launcher still retry for the removed Cast app every 5 s (harmless, ~0.3% CPU) and add an "Assistant Core" entry to the Home chooser; `adb shell pm disable-user --user 0 <pkg>` would silence them (needs a typed yes).
- Voice dictation: the microphone permission is granted; the speech model is fetched on first use; accuracy of the small Vosk model is poor, plan is Whisper on the Dell (see MAINTENANCE.md/VOICE-PLAN.md).
