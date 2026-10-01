# Self-update over Wi-Fi

**Design change (2026-10-01): two packages.** A privileged app that has a /data update loses its privileged status (INSTALL_PACKAGES, priv_app domain) after the next reboot, so the single-package design could update exactly once. Now:
- `com.chris.updater` (apps/updater): tiny, in /system/priv-app, NEVER updated through the update path. Every 6 h and 2 minutes after boot it fetches the signed manifest, verifies it, downloads the APK, checks the SHA-256 and silently installs it as an update of `com.chris.hello`. Holds the public key and URL as assets.
- `com.chris.hello` (apps/clock): a normal app in /system/app. No install privilege; `Updater.java` is only a client (check now, status, health reports, rollback request) over broadcasts protected by the signature permission `com.chris.updater.CONTROL`.
- Rollback: the clock app asks for it after 4 unhealthy starts; the updater also rolls back by itself if an installed version has not reported healthy within 15 minutes. Rollback = uninstall the update so the /system copy takes over, and block that version.
- Flash it with `bash scripts/rebuild_two.sh` (Dell), then `mtk w system_a ~/work/stage_two/system_a.two.bin` (typed yes). The older text below that mentions the app installing itself describes the retired single-package design.

How it works
- The app (`Updater.java`) checks `<baseUrl>/manifest.json` + `manifest.sig` 2 minutes after start and every 6 hours (log view → "check update" to force it).
- `manifest.sig` is a base64 RSA SHA-256 signature made on the Dell with `~/work/clock-private/update_key.pem`; the app verifies it with `assets/update_pub.der`. A bad signature or APK hash is rejected; nothing is installed.
- Manifest: `{"versionCode": N, "versionName": "...", "apkUrl": "app-N.apk", "apkSha256": "...", "minVersionCode": optional, "notes": "..."}`. The clock only installs a HIGHER versionCode than the one running.
- Install = `PackageInstaller` (silent when the app is privileged: scripts/stage_system_priv.sh puts it in /system/priv-app with a privapp-permissions whitelist for INSTALL_PACKAGES/DELETE_PACKAGES). The update APK has NO config; Wi-Fi/Spotify/librespot secrets live in the app's own storage (copied from the flashed APK's assets/config.json on first run).
- Safety: each start increments a counter; the page heartbeat marks the version healthy after 90 s. If an UPDATED version fails to become healthy in 4 consecutive starts, the app uninstalls the update (the /system copy takes over) and blocks that version.

One-time setup (Dell)
1. `bash tools/update/keygen.sh` (creates the signing key; back up `~/work/clock-private/update_key.pem`).
2. Create an empty PUBLIC GitHub repo for the update files; clone it to `~/work/lenovo-spotify-updates`.
3. Put its raw base URL in `~/work/clock-private/update_url`, e.g. `https://raw.githubusercontent.com/OWNER/REPO/main`.
4. `bash scripts/rebuild_clock.sh` (bakes the URL + public key into the flashed APK), then `bash scripts/stage_system_priv.sh` and flash system_a (typed yes).

Publishing an update
1. Bump `android:versionCode` / `versionName` in apps/clock/AndroidManifest.xml (and commit the source change).
2. `bash tools/update/make_update.sh "what changed"` then the printed `git push` in the update repo.

Never put secrets in the update repo: the APK is built with NO_CONFIG=1 and make_update.sh refuses an APK that contains config.json.
