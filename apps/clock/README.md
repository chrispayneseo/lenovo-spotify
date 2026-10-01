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

## Not verified
Everything that needs the device or the internet: Wi-Fi join, TLS on Android 8.1, Spotify calls from the app, LRCLIB, WebView 87 performance, auto-brightness interplay. The Java compiles and the page logic is exercised with the fake bridge only.
