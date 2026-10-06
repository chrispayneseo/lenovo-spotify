# Maintenance image: stop needing the USB cable (plan, 2026-10-06)

Goal: after one more USB session, changes and diagnostics go over Wi-Fi, and the clock cannot silently fill its disk.

## Pieces (all staged on the Dell first; nothing is written to the clock until Chris types a "yes" for the exact command)
1. **system_a.two.bin** (`bash scripts/rebuild_two.sh`): clock app v18+ as a normal /system/app app, the privileged updater (com.chris.updater) in /system/priv-app, and, if `~/.android/adbkey.pub` exists, **ADB over Wi-Fi** (`/adb_keys` + `/system/etc/init/clock-adb.rc`: port 5555 after boot, key-authenticated). Use: `adb connect <clock-ip>:5555`, then `adb logcat`, `adb install -r app.apk`, `adb shell ...`.
2. **oem_a** (`bash scripts/stage_oem_trim.sh`): from the STOCK dump, removing the second copy of our app that confused the package database. Optional: `REMOVE_PKGS="com.google.android.apps.mediashell"` also removes the Cast runtime that crash-loops and fills /data with Crashpad dumps (4.7 GB). Decide this after the snapshot read (see LOG.md). With no REMOVE_PKGS the result is the stock dump itself, so the write would be `mtk w oem_a dumps/partitions/oem_a.bin`.
3. **userdata**: a clean slate (restore of the Phase 2 dump) is recommended with the new system image, because the current /data holds a v17 update record that points at the old /oem copy.

## Why ADB over Wi-Fi is an experiment
- adbd already runs on this build (diag app, 2026-10-01), `ro.adb.secure=1` so only keys in /adb_keys are accepted, `ro.debuggable=0` so it is the unprivileged `shell` user (no root).
- Unverified: whether this build keeps adbd running after boot, whether `service.adb.tcp.port` is honoured, and whether the SELinux label `adb_keys_file` lets adbd read /adb_keys. If it does not work the clock still boots normally; only the Wi-Fi ADB would be missing.
- Security: the port is open on the home LAN but unusable without the Dell's private key (~/.android/adbkey). Do not copy that key elsewhere.

## Order of operations
1. Snapshot read of userdata (reminder 17:30 BST 2026-10-06): is the mediashell crash loop already running in the background, and what is the Java exception?
2. Decide REMOVE_PKGS. Run `bash scripts/rebuild_two.sh` and `[REMOVE_PKGS=...] bash scripts/stage_oem_trim.sh` on the Dell.
3. Claude gives the rule-4 disclosure per write: `mtk w system_a ~/work/stage_two/system_a.two.bin`, `mtk w oem_a ...`, `mtk w userdata dumps/partitions/userdata.bin`. Chris types a yes for each exact command.
4. First boot, check `UPDATE [updater OK, v18 system-copy]`, then `adb connect`.
Undo for each write is in RESTORE.md.
