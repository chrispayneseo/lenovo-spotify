# Lenovo Smart Clock (Gen 1) → Spotify display

Hacking a Lenovo Smart Clock **Gen 1 (CD-24501F)** so it boots into a custom Spotify now-playing/controls app instead of Google's UI. Owner: Chris. Host: macOS (Apple Silicon/Intel — check with `uname -m`).

Full plan (source of truth for phases): https://claude.ai/code/artifact/d0a449db-c1a6-4715-b1ac-716478d40e63

## Device facts
- SoC MediaTek MT8167S, Android Things (expected Android 8.1 / API 27 — confirm via `getprop`)
- 4" 800×480 touchscreen; ~1GB RAM / ~8GB storage (unconfirmed)
- No hidden USB-C. Data access is expected via the **rear USB-A port** using a **USB A-to-A cable** (see repo USB pinout notes). Likely needs a specific boot mode.
- Leaked AVB keys, firmware, patched LK, working ADB/fastboot, SP Flash Tool + BootROM exploit: https://github.com/untocodes/lenovo-cube-hacking
- XDA: https://xdaforums.com/t/lenovo-smart-clock-bootloader-avb-unlock-firmware-region-changer-kernel-source.4130295/

## SAFETY RULES — non-negotiable
1. **Never run any command that writes to the device without Chris typing an explicit "yes" for that exact command.** This includes: `fastboot flash|erase|format|oem|flashing`, `fastboot boot`, `mtk w|wl|wf|e|es|da`, any mtkclient write/erase, SP Flash Tool download/format, `adb shell dd of=`, `pm uninstall`/`pm disable*` on system packages, `setprop persist.*`, `reboot` into modes that auto-flash.
2. **Never write, erase or restore `nvram`, `nvdata`, `persist`, `proinfo`, `protect1`, `protect2`, `seccfg`, `preloader` or `lk`** unless Chris explicitly asks for that partition by name.
3. **No flashing until Phase 2 is complete:** full dump exists, `dumps.sha256` verified, copy exists outside this folder, and one test restore of a non-critical partition succeeded.
4. Before any write, state: the exact command, what partition/state changes, how to undo it, and which backup file restores it.
5. Read-only commands (`getprop`, `fastboot getvar`, `adb shell ls/cat`, `mtk printgpt`, `mtk r`/`rl` reads) are fine without asking.
6. If the device behaves unexpectedly (disconnects, bootloops, unknown mode) — stop and report; don't retry writes.

## Working conventions
- Physical actions (plugging in, holding buttons, reading the screen) → ask Chris and wait.
- Log everything: append each session's commands + key output to `LOG.md` (dated). Save raw outputs under `logs/`.
- Dumps live in `dumps/` (git-ignored). Never commit firmware, keys or dumps.
- Record device facts discovered into the "Findings" section below.
- Prefer Homebrew/pip installs; mtkclient needs `libusb` (`brew install libusb`) and runs from its own venv in `tools/mtkclient`.
- If a tool needs Linux and won't work on macOS, say so and propose options (Linux VM with USB passthrough, spare laptop) rather than hacking around it.

## Phases (gates must pass before moving on)
1. **USB access** — `adb devices` and/or `fastboot devices` list the clock; `fastboot getvar all` + getprops saved.
2. **Backup + unbrick proven** — full mtkclient dump, checksums, off-folder copy, test restore of a non-critical partition, `RESTORE.md` written.
3. **Custom APK test** — hello-world APK (minSdk/targetSdk 27, HOME + IOT_LAUNCHER intent filters) installs and shows full screen; try `cmd package set-home-activity`; fill results table in `LOG.md`.
4. **Replace home UI** (only if 3 blocked) — root/debuggable boot, or modified system image re-signed with leaked AVB keys + rebuilt vbmeta.
5. **Spotify app** — native Kotlin app, PKCE auth, polls `/me/player`, controls, idle clock face. (May be built separately in Cowork.)

## Findings

### Research summary (2026-09-30, untocodes notes + web search; XDA thread was not fetchable, so XDA details are second-hand)
Sources: untocodes/lenovo-cube-hacking `notes/USB.md`, `Flashing.md`, `AVB.md`, `Basics.md`. Page summaries were machine-condensed — verify against the raw notes before acting.

**Port / cable**
- Rear **USB 3.0 Type-A** port (9 pins). Use a **USB A-to-A** cable.
- USB2 pins standard: 1 VBUS (red), 2 D- (white), 3 D+ (green), 4 GND (black). SuperSpeed pins repurposed: 5/6 UART RX/TX (blue/yellow, 1.8 V, 921600 8N1), 7 GND, 8 OTG ID (purple), 9 NC.
- OTG ID is pulled **low internally** (host mode) and must be pulled **high** to disable host mode, opposite to normal OTG.
- 5V: the notes do **not** say to cut VBUS. Standard practice with A-to-A between two powered devices is to cut/insulate the red VBUS wire so the Mac and the clock's own PSU don't back-feed. That is my inference, not from the repo — treat as unconfirmed; ask before using a cable with VBUS connected.
- UART is on the same port (pins 5/6) — `fastboot p2u on` routes the serial console there. Needs a 1.8 V adapter, not 3.3/5 V.

**Fastboot entry (per Flashing.md)**
1. Unplug all cables. 2. Connect A-to-A cable between clock and computer. 3. Hold **Volume +**. 4. Plug in power while holding, keep holding ~10 s.

**MediaTek BootROM / preloader mode**
- Notes say a BootROM exploit exists (no SLA/DAA needed; MTK-bypass referenced) but give no button combo.
- Web search (unverified, from XDA) suggests: hold **Vol+ and Vol-**, attach USB, then insert power; mtkclient should detect it. Some XDA users reportedly soldered to the USB port to reach the host.

**ADB**
- On stock/standard builds ADB is **only enabled when AVB is unlocked**. Catch-22 reported: keys can't be read from RPMB so the device can't complete setup.
- AVB unlock (WRITE operation — needs explicit "yes"): in fastboot, `python at_auth_unlock.py cube_unlock_credentials_v2.zip` (credentials from XDA thread). Relock: `fastboot oem at-lock-vboot!`.
- Debug menu: add `ro.debuggable=1` to factory props in `factory.img` (a write; not for now). Debug builds give a privileged shell.
- USB ID string seen: "MediaTek Inc. iot_mt8167s_som".

**Hardware**: MT8167S (also called MT8516/MT8167A), 1.5 GHz, 1 GB RAM, 8 GB eMMC, 480x800 IPS. Shares SoC with Xiaomi Mi Smart Clock, Lenovo Smart Frame/Display 7, Coral Dev Board Mini.

**Issues / caveats from others**
- Setup paradox above (ADB needs unlocked AVB; setup can't complete).
- TWRP port is work-in-progress.
- Notes contain no safety warnings or SP Flash Tool steps; some users soldered to the port.
- Fastboot commands that change state (`p2u`, `oem`, unlock) are writes under our safety rules — ask first, even `p2u on`.

### Device facts discovered
- **BootROM USB ID: `0e8d:0003`** (MediaTek BootROM, enumerates as ttyACM0 / cdc_acm), seen 2026-09-30 on a Linux Dell via native USB-A, no adapter. Combo used (confirmed): Vol+ held, cable connected, power added while holding, ~10 s then release — i.e. the repo's fastboot sequence. BootROM ID appears briefly at power-on; a second high-speed USB device followed ~1.5 s later (unidentified, possibly fastboot). Device is short-lived; watch `dmesg -w`.
- Normal boot: Lenovo logo, then blank screen with no-Wi-Fi icon, touch works; not visible over USB. `fastboot devices` / `adb devices` empty in normal state.
- Kernel warned `usb2-port2: Cannot enable. Maybe the USB cable is bad?` on the USB 3.0 side; USB 2.0 path (bus 3) works.
- macOS 26 (Darwin 25.6): use `system_profiler SPUSBHostDataType`; `SPUSBDataType` prints nothing. mtkclient on the Mac needs fuse-t (installed) to import.
- **Fastboot USB ID: `0bb4:0c01`** (generic Android fastboot), `fastboot devices` lists it. Reached via Vol+ held while adding power, held until commands were run (watcher loop); the clock does not stay in USB mode after the button is released.
- **`fastboot getvar all` (2026-09-30, raw copy at logs/fastboot-getvar-all.txt on the Dell; serial and at-attest-uuid withheld):**
  - product `mt8167s`, variant `mt8167s_som`, kernel `lk`, version 0.5, bootloader `28a9690f0a13`, preloader `00`.
  - `unlocked: no`, `secure: yes`, `warranty: yes`. AVB unlock needed before any flash.
  - A/B slots: `slot-count 2`, `current-slot b`; both slots successful, retry-count 0, not unbootable.
  - `max-download-size 0x6000000` (96 MiB), erase-block 0x80000, logical block 0x200.
  - Partitions (size): a/b pairs: system 0x20000000 (512 MiB, ext4), vendor 0x4000000 (64 MiB, ext4), boot 0x2000000 (32 MiB), oem 0x1f400000 (~500 MiB), oem_bootloader 0x400000, tee 0x500000, lk 0x60000, vbmeta 0x10000 (64 KiB).
  - Single: userdata 0x13fe56e00 (~5.3 GB, ext4), factory 0x2000000, factory_bootloader 0x1000000, logo 0x800000, metadata 0x2000000, nvram 0x500000, proinfo 0x300000, preloader 0x40000, seccfg 0x40000, dkb 0x200000, kb 0x200000, frp 0x100000, misc 0x100000, para 0x80000.
  - No `protect1`, `protect2`, `nvdata` or `persist` entries in the fastboot list (may still exist in the GPT; check with `mtk printgpt`).
  - Protected per CLAUDE.md rule 2 (never write/erase/restore): nvram, proinfo, seccfg, preloader, lk (lk_a/lk_b).
- **`mtk printgpt` (2026-09-30, Dell/Linux; read-only; raw copy logs/mtk-printgpt.txt on the Dell, contains ME_ID + eMMC CID — keep off GitHub):**
  - SoC MT8167/MT8516/MT8362, HW code 0x8167. Entered BROM mode via Vol+ held while adding power (mtkclient already waiting).
  - Target config 0xe5: **SBC enabled, DAA enabled, SLA disabled**, SWJTAG enabled, mem read/write auth True, cmd 0xC8 blocked. Device "protected"; mtkclient bypassed it with the **Kamakiri** exploit (payload mt8167_payload.bin) and patched DA1/DA2 in RAM (RAM only). `--auth` file not needed.
  - eMMC `FN62MB`: USER 0x1d2000000 (~7.3 GiB), Boot1 0x400000, Boot2 0x400000, RPMB 0x80000, GP1-4 = 0.
  - GPT matches fastboot's list (29 entries): proinfo, nvram, misc, kb, dkb, seccfg, para, frp, metadata, logo, lk_a/b, tee_a/b, boot_a/b, system_a/b, vbmeta_a/b, vendor_a/b, oem_bootloader_a/b, factory, factory_bootloader, oem_a/b, userdata. Total 0x1d2000000 bytes, 0xe90000 sectors. First partition (proinfo) starts at 0x5000.
  - No nvdata/persist/protect1/protect2 in the GPT. **The preloader is not in the GPT — it lives in eMMC boot1/boot2 and must be dumped separately for a complete backup.** RPMB (0x80000) also exists.
- **Phase 2 complete (2026-09-30):** all 29 partitions + gpt/gpt_backup/hwparam + boot1/boot2 dumped and sha256-verified (dumps.sha256, 35 files), copied to a SanDisk USB and re-verified, `logo` test restore passed (write OK, read-back identical, normal boot). RPMB not dumped. See RESTORE.md.
- **Offline analysis of dumps (2026-09-30):** system_a is system-as-root ext4; WebView present (system/app/webview); stock launcher candidates: IoTLauncher (system/app) and com.google.assistant.launcher (oem_a); `ThingsAdbEnabler` priv-app likely gates ADB; factory partition (ext2 "factory_iot") holds just factory.prop (wifi country GB, locale en-GB, update channel gb-stable-channel). Props in build.prop/default.prop are root-only: read with sudo.
- **Build (from system_a image):** fingerprint `Things/iot_mt8167s_som/mt8167s_som:8.1.0/OIMJ.201212.001/7030234:user/release-keys`; Android 8.1.0, SDK 27; type=user, release-keys; ro.secure=1, ro.adb.secure=1, ro.debuggable=0. Device/model/name `mt8167s_som` / `iot_mt8167s_som`.
- **Cable/power finding (2026-09-30):** the A-to-A cable in use has VBUS connected (clock kept running on USB power with its adapter unplugged). To fully power off the clock, unplug BOTH the power adapter and the USB cable.
- **AVB unlocked 2026-09-30** via scripts/unlock_guarded.sh (unlock + `set_active a`); avb-locked 0, avb-min-versions 4096:0,4097:0, factory digest NOT cleared. Undo: `fastboot oem at-lock-vboot!`, `fastboot set_active b`, `fastboot reboot`. First boot after unlock showed spinning Google colours (status: under investigation).
- **PHASE 3 PASSED (2026-09-30):** without ADB or a cable mod: AVB unlock + slot A, vbmeta_a flags=1 (verity off), oem_a modified to add /app/com.chris.hello/app.apk (apps/hello, dist/hello.apk). Boots straight into the Hello Clock app (default home = Always). Home candidates seen in the chooser: "Assistant Core" and "Hello Clock". The stock HOME is com.android.iotlauncher (priority -998). Undo list in RESTORE.md. ADB over USB still unavailable (host-mode port needs a modified cable).
- **Standalone (2026-09-30):** boots straight into the Hello Clock app with only the power adapter; USB cable needed only for flashing.
- **Recon #2 (2026-09-30):** device tree has als_ps (light/prox) node, no sensor feature XML; WebView = Chromium 87.0.4280.101; A/B OTA enabled with update_engine + GMS check-in (channel gb-stable-channel) — block/disable updates before joining Wi-Fi (inference: OTA would target slot B).
- **Diag app results (2026-10-01):** verifiedbootstate=orange, veritymode=disabled, slot _a, adbd running with usb config adb (port stays host mode), update_engine running, NO Android light sensor (only a dynamic-sensor meta entry), RAM 974 MB (727 available), WebView 87.0.4280.101, Wi-Fi radio enabled but unconnected, touch OK. Kernel has no compiled software USB role switch (CONFIG_MTK_MUSB_SW_WITCH_MODE absent).
- **Updates blocked (2026-10-01):** system_a edited (update_engine.rc + `disabled`); diag app confirms init.svc.update_engine unset. Check-in apps still present. Auto-brightness follows ambient light via the platform (no app-visible light sensor).
- **PHASE 5 RUNNING (2026-10-01):** oem_a now holds the Clock Display app (apps/clock, package com.chris.hello v3: WebView shell + apps/clock-ui, Wi-Fi join, Spotify refresh-token polling, LRCLIB lyrics). Built on the Dell with a private config (Wi-Fi + Spotify token baked into the APK; never commit it). Chris reports it works (Wi-Fi joined, status line OK). Lessons: WebView needs setUseWideViewPort (page is 800 CSS px, screen is 533 dp), `touch-action:none` for swipe, and the first config had README placeholder Wi-Fi text. oem_a now holds v4 (4.0-clock batch build: bigger cover, seek, lyric fit + plain fallback, hidden status line, WebView watchdog, device-picker scroll, 60 s idle return); image sha ffa26756…cb1e; Chris reports it all works (2026-10-01). Previous: v3c 627fde85…ed2e. Undo = v1 image or stock dump (RESTORE.md).
- **SPEAKER WORKS (2026-10-01):** the clock is a Spotify Connect speaker ("Smart Clock"). Path: Speaker.java runs the bundled librespot 0.8.0 (static ARMv7, built against a patched musl: apps/speaker/patch_musl.py) with the pipe backend → AudioTrack; ConnectProxy gives it DNS for HTTP/AP; the dealer websocket ignores --proxy (librespot bug) so musl reads $RESOLV_CONF (app writes the network's DNS). Lessons: Android's app seccomp filter kills (SIGSYS, exit 159) syscalls newer than ~Android 8 (clock_gettime64, futex_time64, statx, ...) and children inherit it → musl patched to answer ENOSYS in-process so its own fallbacks run, fstatat via fstatat64, no vDSO; qemu-user's own vDSO issues time64 syscalls, so strace there is only meaningful with the vDSO disabled; global `touch-action:none` breaks touch scrolling in child lists (use pan-y on the list and its children). Credentials: one-off `librespot --enable-oauth` login on the Dell → credentials.json baked into the private config (secret). oem_a image sha (v6.3) 768c17e2…fc4e. Build tooling: apps/speaker/*, scripts/rebuild_clock.sh.
- **SELF-UPDATE WORKS (2026-10-01):** the app is installed as a privileged system app (system_a: /system/priv-app/ClockDisplay + /system/etc/permissions/privapp-permissions-clockdisplay.xml for INSTALL_PACKAGES/DELETE_PACKAGES; staged by scripts/stage_system_priv.sh, sha 4a89378a…9324; oem_a still holds v6.3 as a lower-version fallback). Updater.java checks <baseUrl>/manifest.json+.sig (RSA-SHA256, key in assets/update_pub.der; signing key ~/work/clock-private/update_key.pem on the Dell, public fingerprint 09b8b8f8…e216) from the public repo github.com/chrispayneseo/spotify-lonovo (raw.githubusercontent.com), downloads the APK, checks its sha256, and installs it silently via PackageInstaller. First live update v10→v11 succeeded without a flash: log header `update idle (v11, updated-system-app, install-permission granted)`. Publishing: bump versionCode, `bash tools/update/make_update.sh "notes"` on the Dell, upload app-N.apk, manifest.sig, manifest.json by hand on github.com (git push does not work from the Dell). Rollback: 4 unhealthy starts of an updated version → uninstall the update, block that version. Lessons: as a priv-app the process runs in SELinux domain `u:r:priv_app:s0` (read from /proc/self/attr/current); the librespot copy in app storage did not start there, but exec from the native lib dir (/data/app/<pkg>/lib/arm/liblibrespot.so, packaged as lib/armeabi-v7a/liblibrespot.so) works; secrets live in the app's own storage (config.json copied from the flashed APK's assets once), update APKs are built NO_CONFIG.
- Not yet captured: Wi-Fi/network behaviour, OTA behaviour on the gb-stable-channel, Phase 5 (Spotify) results.
- **Two-package self-update + clean slate (2026-10-07):** the single priv-app lost its privilege after a reboot once a /data update existed, so the clock app (com.chris.hello) is now a normal /system/app app and the installer is a separate, never-updated privileged app (com.chris.updater). Verified end to end: the installer installs updates silently from github.com/chrispayneseo/spotify-lonovo, and its rollback (uninstall the update, block that version) works. Lesson: `sendBroadcast(intent, permission)` delivers only to receivers that HOLD the permission; a package that defines a permission does not hold it unless it requests it (the clock app works around it since v20).
- **The "stuck on the Lenovo logo" failures (2026-10-03 to 10-06) were NOT hardware, power, slot or our images:** `com.google.android.apps.mediashell` (stock /oem app) crash-looped every ~2 s (SIGTRAP in Chromium, no Java stack saved) from the first boot; Crashpad dumps in /data/data/com.google.android.apps.mediashell/app_cast_shell/Crashpad/pending grew ~135 MB/h to 4.7 GB until /data was full and boot never completed. A userdata restore only bought a day or two. Fix: oem_a rebuilt from the stock dump WITHOUT mediashell (scripts/stage_oem_trim.sh). After that: crash log empty, /data 4% used, no crash loop. The stock slot b failed the same way because the state is in the shared userdata. Everything on the flash partitions (system, vendor, boot, oem, vbmeta, lk, nvram, proinfo, seccfg, factory, kb, dkb...) was verified identical to the dumps while debugging.
- **ADB over Wi-Fi works (2026-10-07):** `/adb_keys` (the Dell's key) + `/system/etc/init/clock-adb.rc` (service.adb.tcp.port=5555 after boot); `adb connect <clock-ip>:5555` gives an unprivileged shell (ro.debuggable=0). The clock's address was 192.168.0.15; the avahi entry `4357d1d5eb14e624.local` (.175) is a different librespot device, not the clock. See OPERATIONS.md.
- Device state now: system_a b691f10f…f4a0 (two-package + ADB), oem_a 33055991…2f1d (no mediashell), vbmeta_a patched, slot a, userdata fresh. Undo/backup files on the Dell: ~/work/now/{system_a,oem_a}.bin (v16 / v6.3 states) and dumps/partitions/*.
- **Slot trap found and fixed (2026-10-07):** the "Google Home setup page" and the dead ADB port were the STOCK slot B booting: `fastboot getvar` showed current-slot b, slot-unbootable a=yes, slot-retry-count a=0, slot-successful a=no. With update_engine disabled nothing marked slot A successful, so the bootloader counted its tries down and fell back to B (this also fits the earlier logo-stuck days and "version went back"). Mediashell's CastWebContentsActivity (usagestats: MainActivity paused ~16 s after start, Cast page 30-40 ms later) came from oem_b. Fix: system_a gets `/system/etc/init/clock-slot.rc` (sha 5850a50f…2fadf, scripts/stage_slot_mark.sh): after boot_completed start update_engine + `clock_ue_timer` (sh -c "sleep 150", seclabel u:r:shell:s0); stopped at ~170 s uptime (confirmed), then `fastboot set_active a`. Result: current-slot a, slot-successful a=yes b=yes, clock face, no Google page, ADB on :5555 works. Lesson: after writing slot-A partitions always confirm `current-slot a` before debugging anything else. Usagestats are flushed to disk only about every 20 min.

- **Weather live (2026-10-07):** v23 shows Open-Meteo weather (strip on the clock page + 4th page on the last dot); installed over Wi-Fi by the updater, location set with `adb shell am broadcast -n com.chris.hello/.WeatherReceiver --es lat .. --es lon .. --es name ..` (DUMP-protected receiver; coordinates kept out of the repo). See OPERATIONS.md "Weather".
