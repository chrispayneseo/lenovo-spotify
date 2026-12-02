# LOG

Append each session's commands + key output, dated. Raw outputs go in `logs/`.

## 2026-09-30 — Session 1 (cloud, no device access)
- Linux cloud container; cannot reach the Mac or USB. No device commands run.
- No write/flash/erase/partition commands run.
- Scaffolded dumps/, logs/, tools/, .gitignore, LOG.md; added CLAUDE.md.
- Researched untocodes/lenovo-cube-hacking notes (USB, Flashing, AVB, Basics). XDA thread blocked by proxy; partial info via web search only.
- TODO (on Mac): check `uname -m`, brew, python3; install android-platform-tools, libusb, mtkclient venv in tools/mtkclient.

## 2026-09-30 — Mac environment (reported by Chris)
- `uname -m` → arm64 (Apple Silicon, MacBook Air)
- `brew --version` → command not found (Homebrew not installed)
- `python3 --version` → Python 3.9.6 (system)
- Plan: install Homebrew, android-platform-tools, libusb, python@3.12; mtkclient venv in tools/mtkclient/venv.

## 2026-09-30 — Tool install (Mac, reported by Chris)
- Homebrew 7.0.7 installed at /opt/homebrew (PATH added to ~/.zprofile).
- brew: libusb 1.0.30, python@3.12 (3.12.14), cask android-platform-tools 37.0.1 (adb 1.0.41, fastboot 37.0.1-15733141).
- Repo cloned to ~/lenovo-spotify; venv at tools/mtkclient/venv (py3.12); mtkclient 2.1.4 (commit cd25cf9) pip-installed.
- PROBLEM: `mtk --help` fails: `OSError: Unable to find libfuse` (from mfusepy, imported at startup). No device involved.
- Next: try `brew install --cask macos-fuse-t/cask/fuse-t` (kext-less); fallback macFUSE or Linux VM.

## 2026-09-30 — libfuse fixed (Mac, reported by Chris)
- Installed cask fuse-t 1.2.7 (`brew install --cask macos-fuse-t/cask/fuse-t`, pkg installer, sudo). No kext, no extra env var needed.
- `mtk --help` now prints usage from tools/mtkclient/venv. Tooling for Phase 1 is ready.
- Device still NOT connected. Open question: A-to-A cable VBUS state (cut vs intact) — unanswered.

## 2026-09-30 — Cable (reported by Chris)
- Cable: A-to-A, blue, printed "30V VW-1" (insulation rating; says nothing about wiring). Likely USB 3.0 (blue). VBUS state and pins 5-9 wiring UNKNOWN.
- Concern: USB3 cable could pass clock's UART/ID pins (5,6,8) to the Mac's SS lines; VBUS may be connected both ends.
- Next: multimeter continuity per pin, or use USB 2.0-only A-A; do not plug into Mac until resolved. Clock still not connected.

## 2026-09-30 — First connection attempt, read-only detection (reported by Chris)
- Setup: clock's own power adapter connected; A-to-A (blue, "30V VW-1") cable via USB A-to-C adapter to MacBook Air. Clock screen dark/appears off. No button combo held yet. VBUS/pin wiring of cable+adapter still unverified (Chris proceeded anyway).
- `system_profiler SPUSBDataType` -> no output (unexpected; should list buses) -- re-run to file to confirm.
- `adb devices` -> empty list.
- `fastboot devices` -> no output.
- Result: clock not detected in default state.
- Next: repo fastboot sequence (unplug clock power only, hold Vol+, replug power, hold ~10 s), then re-run read-only checks.

## 2026-09-30 — Detection during normal boot (reported by Chris)
- Clock booted normally: Lenovo logo, then blank screen with no-Wi-Fi icon, touchscreen responsive. No fastboot/BootROM combo was used. Advised: do not connect Wi-Fi or accept setup/update prompts (inference: OTA could change firmware/AVB state).
- macOS is Darwin 25.6.0 (Tahoe): `system_profiler SPUSBDataType` prints nothing; use `SPUSBHostDataType` instead.
- `system_profiler SPUSBHostDataType` -> 2 built-in USB 3.1 buses (AppleT8142USBXHCI), no devices attached.
- `ioreg -p IOUSB` (noisy filter) -> only the two XHCI controllers, no devices.
- `adb devices` -> empty; `fastboot devices` -> empty.
- Result: clock not visible over USB in normal boot. Next: repo fastboot sequence (unplug clock power only, hold Vol+, replug power while holding ~10 s), then `fastboot devices` + `system_profiler SPUSBHostDataType`.

## 2026-09-30 — Dell (Linux, hostname alfred) detection (reported by Chris)
- Mac attempts: no device seen (adapter never validated with a known device; fastboot attempt result unclear).
- Dell Linux, native USB-A, no adapter: installed adb/fastboot/usbutils via apt. Normal state: lsusb shows no MediaTek device; adb/fastboot empty.
- Attempt used repo FASTBOOT sequence, confirmed by Chris: Vol+ held, power added while holding, held ~10 s then released (NOT the Vol+/Vol- combo):
  - `usb 3-3: new full-speed USB device number 23`, idVendor=0e8d idProduct=0003 bcdDevice=1.00, no strings -> MediaTek BootROM.
  - `cdc_acm 3-3:1.0: ttyACM0: USB ACM device` (also usbserial_generic / option drivers registered).
  - ~1.5 s later `usb 3-2: new high-speed USB device number 25` (unknown; possibly re-enumeration).
  - `usb usb2-port2: Cannot enable. Maybe the USB cable is bad?` (SuperSpeed side; USB2 path works).
- No commands sent to device. Nothing written. Next: stop ModemManager, install mtkclient in venv + udev rules on Dell, read-only `mtk printgpt` only.

## 2026-09-30 — FASTBOOT DETECTED (Dell, Linux; reported by Chris via screenshot)
- Watcher (`watch -n 0.5 'lsusb | grep -v ...; fastboot devices'`) while holding Vol+ and adding power showed:
  - `lsusb`: Bus 003 Device 053: ID 0bb4:0c01 (generic Android fastboot ID; usb.ids labels it "HTC Dream/ADP1").
  - `fastboot devices`: one device in `fastboot` state (serial kept out of repo; record only in logs/).
- Phase 1 gate partly met: `fastboot devices` lists the clock. Remaining: `fastboot getvar all` saved to logs/, and getprops (needs ADB, not available on stock).
- Nothing written. No flash/unlock/oem/p2u commands run.

## 2026-09-30 — fastboot getvar all (Dell, pasted by Chris)
- Command: `fastboot getvar all 2>&1 | tee logs/fastboot-getvar-all.txt` (read-only). Output on Dell only (contains serial). Summary in CLAUDE.md Findings.
- Key: mt8167s_som, lk, unlocked: no, secure: yes, A/B (current slot b), 2x system 512 MiB, userdata ~5.3 GB.
- Phase 1 gate: fastboot devices lists clock = MET; getvar all saved = MET; getprops = NOT YET (ADB not available on stock build).
- No write commands run.

## 2026-09-30 — mtkclient on Dell (Linux, Ubuntu 24.04-ish, Python 3.12.3)
- apt: libusb-1.0-0, python3-venv, python3-pip, git already present. venv at tools/mtkclient/venv; mtkclient 2.1.4 (commit cd25cf9) installed; `mtk --help` OK (no libfuse issue on Linux).
- `sudo systemctl stop ModemManager` (undo: `sudo systemctl start ModemManager`).
- Upstream udev rules cloned to ~/mtkclient-src (outside repo): 50-android.rules (747 lines, skip), 51-edl.rules (Qualcomm/LG/Sierra, skip), 52-mtk.rules (0e8d etc., MODE=0666).
- Plan: install only `SUBSYSTEM=="usb", ATTR{idVendor}=="0e8d", TAG+="uaccess"` as /etc/udev/rules.d/52-mtk.rules. Then read-only `mtk printgpt` after Chris says yes.

## 2026-09-30 — `mtk printgpt` SUCCESS (Dell; pasted by Chris)
- Command: `mtk printgpt 2>&1 | tee logs/mtk-printgpt.txt` (read-only per rule 5). Clock entered BROM via Vol+ while adding power; Kamakiri exploit + DA load in RAM succeeded; GPT printed.
- SBC on, DAA on, SLA off; eMMC FN62MB; USER 7.3 GiB; boot1/boot2 4 MiB each; RPMB 512 KiB. Full details in CLAUDE.md Findings (ME_ID/CID withheld).
- No write/erase/flash run. Clock remains in DA mode until power is unplugged.
- Next (Phase 2): full dump — check `mtk r --help` / `mtk rl --help` first; include boot1/boot2 (preloader) and consider RPMB; need ~8 GB free on Dell + off-folder copy + sha256.

## 2026-09-30 — Phase 2 Run 1: `mtk rl dumps/partitions` (Dell)
- First attempt: `DaHandler - Please disconnect, start mtkclient and reconnect.` (clock was already powered/connected; no read happened). Fixed by starting mtkclient first, then Vol+ while adding power.
- Chris reports: "all dumped partitions success" (not yet verified by file sizes).
- Added scripts/check_dump.py (compares dump file sizes to GPT lengths).
- Remaining: verify sizes, boot1/boot2 (preloader) dumps, sha256 -> dumps.sha256, off-folder copy, test restore (WRITE — needs explicit yes), RESTORE.md.

## 2026-09-30 — Phase 2 Run 1 verified (Dell)
- `python3 scripts/check_dump.py dumps/partitions` -> 29/29 partitions OK (every file matches GPT length; userdata 5366967808 bytes).
- Extra files written by mtkclient (keep): .state, gpt, gpt_backup, hwparam.
- Size check only; content integrity to be covered by sha256 (and optionally a second read).
- Next: boot1 + boot2 dumps (each needs mtkclient started first, then Vol+ while adding power), then sha256, off-folder copy, test restore (WRITE, explicit yes).

## 2026-09-30 — Phase 2: boot1/boot2 dumped (Dell)
- `mtk r preloader dumps/boot1_preloader.bin --parttype boot1` and `... dumps/boot2.bin --parttype boot2` (read-only). Second command ran without re-entering BROM (mtkclient kept the session).
- Both files 4194304 bytes (= eMMC Boot1/Boot2 size 0x400000). Logs in logs/ (contain ME_ID + CID; not committed).
- RPMB (0x80000) not dumped: `mtk da rpmb r` counts as `da` under rule 1 (needs explicit yes) and RPMB isn't restorable without keys. Skipped for now.
- Dump set: dumps/partitions/ (29 partitions + gpt, gpt_backup, hwparam, .state), dumps/boot1_preloader.bin, dumps/boot2.bin.
- Next: sha256 -> dumps.sha256 (repo root, git-ignored) + `sha256sum -c`, off-folder copy (verified), test restore (WRITE: explicit yes, non-critical partition only), RESTORE.md.

## 2026-09-30 — Phase 2: checksums verified (Dell)
- Created dumps.sha256 (35 files, repo root, git-ignored) with `( cd dumps && find . -type f ! -name '.state' -print0 | sort -z | xargs -0 sha256sum ) > dumps.sha256`.
- Verify from inside dumps/: `( cd dumps && sha256sum -c ../dumps.sha256 )` -> 0 failures, all OK. (Running -c from repo root fails with "No such file" because paths are relative to dumps/ — instruction error on my side, not a dump problem.)
- Gate 3 status: full dump = YES; dumps.sha256 verified = YES; off-folder copy = NOT YET; test restore = NOT YET.

## 2026-09-30 — Phase 2: off-folder copy verified (Dell -> SanDisk)
- Destination: SanDisk Mint live USB (sdc), ext4 partition "writable", mounted /media/chris/writable, folder lenovo-clock-backup-2026-09-30/ (chown'd to chris). Samsung T5 (sda, exFAT) was the alternative, not used (Chris chose SanDisk).
- Copied: dumps/, dumps.sha256, logs/ via rsync + sync. Verified from inside the copied dumps/: `sha256sum -c ../dumps.sha256` -> 0 failures, all OK.
- Caveat noted to Chris: persistence partition of a live USB; do not re-flash that stick without saving the backup.
- Gate 3 status: full dump = YES; dumps.sha256 verified = YES; copy outside folder = YES; test restore = NOT YET.
- Wrote RESTORE.md as a DRAFT (untested write commands). Not committed copies of dumps/keys.
- Proposed test restore (needs explicit yes): `mtk w logo dumps/partitions/logo.bin` (identical bytes back).

## 2026-09-30 — Test restore authorised (Phase 2 gate)
- Chris typed: "yes, mtk w logo dumps/partitions/logo.bin" (exact command per rule 1/4). Partition: logo (8 MiB, not protected). Source file = our own dump (identical bytes).
- Undo: re-run same command (source is the original dump); backups: dumps/partitions/logo.bin and SanDisk copy.
- To be executed by Chris on the Dell (Claude has no device access). Result: pending — record write output, hash of read-back vs dump, and boot behaviour.

## 2026-09-30 — Test restore executed: `mtk w logo dumps/partitions/logo.bin` (Dell; output pasted by Chris)
- sha256 of dumps/partitions/logo.bin before: c4d9e425d090448a9289b8e62c34cc0fc8c6b3c11148cb259bad755bcbaa673d.
- Write: `Wrote dumps/partitions/logo.bin to sector 95784 with sector count 16384` (0x2ec5000, 8 MiB = GPT logo offset/length). 7.41 MB/s. Raw output logs/mtk-w-logo.txt (Dell only; has ME_ID/CID).
- Read-back `mtk r logo /tmp/logo_check.bin`: sha256 identical to the dump -> write+read path verified.
- Wrote identical bytes, so flash content unchanged. Does not prove restore of large/protected partitions (same mechanism).
- Pending: Chris to power-cycle normally and report whether the clock still boots to the same screen. Phase 2 gate 3 "test restore" = write+verify YES, boot check pending.

## 2026-09-30 — Phase 2 COMPLETE
- Chris power-cycled normally after the logo write: boots normally to the same screen (no-Wi-Fi / cannot-connect screen). Test restore = PASS.
- Gate 3: full dump YES; dumps.sha256 verified YES; off-folder copy (SanDisk) verified YES; test restore (logo) YES. RESTORE.md finalised with scope limits.
- Known gaps: RPMB not dumped; only single-partition write proven; getprops not captured (ADB needs AVB unlock = write); SP Flash Tool fallback untried.
- No further writes planned without a new explicit yes.

## 2026-09-30 — Phase 3 planned (no device actions)
- Read hack-plan doc (Claude Docs, d0a449db...) for Phase 3/4 details. Wrote PHASE3-PLAN.md.
- Key finding: stock ADB is gated on AVB unlock (repo USB.md), unlock is a write with RPMB-held state we did not back up; plan orders steps by reversibility: offline analysis of dumps -> build APK -> Option B (factory props via BootROM) or Option A (AVB unlock) -> test table with R/W classification.
- XDA + googlesource blocked from cloud session; at_auth_unlock.py commands not verified (Chris to read the script locally before any yes).
- No commands run on the clock.

## 2026-09-30 — Phase 3 Step 1 started (offline analysis)
- Added scripts/step1_offline.sh (read-only loop mounts of system_a, vendor_a, oem_a, factory from dumps/; prints props/apps/WebView; optional avbtool; ends with dumps.sha256 recheck). Output -> logs/step1-offline.txt on the Dell. No device access.
- Result: pending (Chris to run and paste).

## 2026-09-30 — Phase 3 Step 1 results (offline, Dell; Chris pasted)
- `bash scripts/step1_offline.sh` ran clean; dump integrity line = 0; no leftover mounts. Dumps untouched.
- Filesystems: system_a ext4 (system-as-root: init, *.rc, fstab.mt8167/mt8516 at top; apps under system/), vendor_a ext4, oem_a ext2 ("oem"), factory ext2 (volume "factory_iot").
- build.prop / default.prop are root-only (-rw-------), so the prop grep printed nothing as a normal user. Need `sudo` to read (still read-only). Fingerprint/SDK still unknown.
- system/app: AndroidThings, IoTLauncher, WifiSetup, DeskClock, webview (system/app/webview/webview.apk, plus webview_zygote32 and android.software.webview.xml), HTMLViewer, GoogleTTS, Bluetooth*, MediaControlService, IoTBatteryControlService, etc.
- system/priv-app: IoTSetupWizard, IoTSystemUI, ThingsAdbEnabler, PrebuiltGmsCoreThings, GoogleServicesFrameworkReleasePrebuilt, com.google.assistant.core, ...dragonglass.platform.androidthings.system, PackageInstaller, SettingsProvider, Shell, ManagedProvisioning, DeviceManagementService, etc.
- oem_a: app/ com.google.assistant.launcher, com.google.android.apps.mediashell (Cast), com.google.android.marvin.talkback, com.google.android.things.sparrow.oem; priv-app/ com.google.assistant.core; oem.prop, kernel.dtb, fonts, media.
- factory (ext2): only factory.prop + data/locale_list.txt. factory.prop = ro.boot.wificountrycode=GB, ro.product.locale=en-GB (+language/region), ro.update.default_channel=gb-stable-channel. No device IDs seen. Tiny/plain => Option B (edit factory props) is mechanically easy. The update-channel prop suggests OTA via a Google Things channel (relevant to Wi-Fi/OTA risk).
- Lead: `ThingsAdbEnabler` priv-app is the likely component gating ADB (repo: Util.isDeviceAvbUnlocked). Reading it (read-only) should tell whether Option B (ro.debuggable) can enable ADB.
- avbtool not installed.

## 2026-09-30 — Phase 3 Step 1b results (props from system_a, Dell; Chris pasted)
- From system_a (slot a image; current slot on device is b — not compared): ro.build.version.sdk=27, release 8.1.0, type=user, tags=release-keys.
- ro.build.fingerprint=Things/iot_mt8167s_som/mt8167s_som:8.1.0/OIMJ.201212.001/7030234:user/release-keys
- ro.product.model/name=iot_mt8167s_som, ro.product.device=mt8167s_som.
- ro.secure=1, ro.adb.secure=1, ro.debuggable=0 (locked-down user build).
- Closes the Phase 1 getprops gap (read from the image, not over ADB).
- ThingsAdbEnabler: priv-app with ThingsAdbEnabler.apk (12,633 bytes) + oat/arm/*.odex,*.vdex. Copied to ~/work/things_adb (outside repo, not committed).
- Dump integrity after: 0.

## 2026-09-30 — ThingsAdbEnabler analysis (read-only, Dell; Chris pasted)
- Package com.google.android.things.internal.adb v27/8.1.0; perms RECEIVE_BOOT_COMPLETED, WRITE_SECURE_SETTINGS, MANAGE_USB; components: .BootReceiver (BOOT_COMPLETED), .UsbHostConfirmationService (permission MANAGE_USB). APK has no classes.dex (code is in oat/arm/*.vdex/.odex).
- Strings from the vdex: "Detected AVB unlocked user build device. Enabling ADB"; "Device locked, blocking ADB connection from host: "; "Device unlocked, allowing ADB connection from host: "; "Failed to enable ADB, Settings.Global.ADB_ENABLED is restricted"; Util.isDeviceAvbUnlocked; VERIFIED_BOOT_STATE_PROP / VERIFIED_BOOT_STATE_UNLOCKED; adb_enabled; allowUsbDebugging / denyUsbDebugging; EXTRA_ADB_HOST_KEY / FINGERPRINT.
- Reading: on boot, if verified-boot state is unlocked on a user build, it sets Settings.Global adb_enabled=1 and auto-approves host keys; if locked, it blocks host ADB. No ro.debuggable check seen in this app's strings -> Option B (factory ro.debuggable=1) is unlikely to enable ADB on its own.
- New idea (Option C, unverified): pre-seed ADB state offline in userdata (adb_enabled=1, our adb pubkey in /data/misc/adb/adb_keys, maybe persist.sys.usb.config=adb), written back via BootROM; no AVB unlock. Needs read-only inspection of userdata.bin first (Step 1c) and SELinux labels.
- No device access.

## 2026-09-30 — Decision: Option A (AVB unlock) chosen by Chris
- Chris chose Option A over C. No unlock command run. Rule 3 satisfied (Phase 2 complete).
- Prep (read-only): obtain at_auth_unlock.py and cube_unlock_credentials_v2.zip locally (not in repo), read the script, list its exact fastboot commands; decide on RPMB dump first (`mtk da rpmb r` needs explicit yes; recommended).
- Rule-4 disclosure + explicit yes required for EACH `fastboot oem` command the script issues.

## 2026-09-30 — at_auth_unlock.py read (AOSP master, pasted by Chris)
- Unlock flow (AuthenticatedUnlock): `fastboot oem at-get-vboot-unlock-challenge` -> `fastboot get_staged <challenge>` -> local signing with PIK cert/PUK cert/PUK key from the zip -> `fastboot stage <credential>` -> `fastboot oem at-unlock-vboot` -> `fastboot getvar at-vboot-state` (success if avb-locked=0).
- **`--clear_factory_digest` defaults to TRUE**: after a successful unlock the script also runs ClearFactoryPersistentDigest: `fastboot stage <digest_data>` + `fastboot oem at-write-persistent-digest`. The repo's documented command (no flags) therefore does BOTH. Not needed unless we edit `factory`; original digest unknown so not known to be undoable.
- Plan: pass `--clear_factory_digest=false` and `-v` (prints every fastboot command). Also implies `factory` is verified via a persistent digest, so editing factory.prop (Option B) would need it cleared anyway.
- Still needed before any yes: zip listing, RPMB-dump decision, relock-command confirmation, script's ClearFactoryPersistentDigest body (lines ~378-426) and requirements (lines ~36-52).
- No command run on the clock.

## 2026-09-30 — Unlock script invoked early (no device effect)
- Chris ran `python3 ~/work/avb/at_auth_unlock.py -v --clear_factory_digest=false ~/work/avb/cube_unlock_credentials_v2.zip` BEFORE the rule-4 disclosure / explicit yes.
- Result: `error: path argument '.../cube_unlock_credentials_v2.zip' does not exist` (argparse error in main(), before AuthenticatedUnlock) => NO fastboot command was issued; clock unchanged. Also SyntaxWarnings (invalid escape '\.') from the old script under Python 3.12 — harmless.
- Script facts: dependencies Python 2.7/3.2+, PyCrypto 2.5+ (pycryptodome in the mtkclient venv provides `Crypto`), fastboot in PATH. ClearFactoryPersistentDigest writes a zero-length digest for `avb.persistent_digest.factory` (`stage` + `oem at-write-persistent-digest`); docstring says it's normally cleared on unlock and "no harm"; note py2-style `out.write(str)` would fail under Python 3 (irrelevant while the flag is false).
- Credentials zip not yet present. Still no approval given for any unlock command.

## 2026-09-30 — Credentials zip source + slot warning (unverified)
- cube_unlock_credentials_v2.zip is not in the GitHub repo and XDA is blocked from the cloud session; Chris must download it from the XDA Smart Clock thread (login may be required) into ~/work/avb/ (outside repo). Smart Display 7 has a separate thread (different credentials).
- Search snippet (second-hand, unverified): after the AVB unlock "the stock android things [does] not boot — only the factory firmware located on Slot A will boot". Clock currently runs slot B. If true, unlock may stop slot B booting; must be confirmed from the XDA first post before any yes.
- No unlock command run; no device interaction.

## 2026-09-30 — Another early attempt (no device effect)
- Chris typed `at_auth_unlock.exe cube_unlock_credentials_v2.zip` in ~/work/things_adb: `command not found` (shell error; no fastboot call). Implies the XDA download may include a Windows .exe build; advised NOT to run forum binaries — use the readable AOSP at_auth_unlock.py instead.
- Still no rule-4 disclosure given / no yes; still waiting on: zip listing + sha256, XDA slot/boot warning text, RPMB-dump decision.

## 2026-09-30 — Wrong file in Downloads
- Chris reported having only a "client secret" in Downloads (not the AVB unlock zip). Not related to the clock's unlock; advised not to paste/open it in chat or commit it. Added client_secret*, *.env, token.json patterns to .gitignore.
- Still missing: cube_unlock_credentials_v2.zip from the XDA Smart Clock thread, plus XDA slot/boot warning text and RPMB decision.

## 2026-09-30 — XDA first post (screenshot from Chris)
- Confirms relock command with the exclamation mark: `fastboot oem at-lock-vboot!`.
- Downloads listed: AVB Unlock tool (link "Here"), Factory partition changer (locale changer), Google kernel source (deadman96385/android_kernel_lenovo_mt8167s), stock partition dump (deadman96385/things_mt8167s_som_dump), stock fastboot firmware with warning "only flash if you have to ... downgrading may brick" . Credit: @deletescape for AVB key/firmware leak/region changer. Post last edited Sep 10, 2024.
- Text above the relock command (unlock instructions / slot warning) not yet seen. Still waiting for it, for the zip listing + sha256, and RPMB decision. No unlock approved or run.

## 2026-09-30 — XDA bundle listing (Chris, Dell)
- Downloaded Cube-AVB-factory-Unlock.zip (5,370,378 bytes, sha256 37454a42e689bd5cfa8c5c759aa2f5a052af1abc3505e29e5c93786027a3198f), copied to ~/work/avb/ (outside repo; NOT unpacked yet).
- Contents: adb.exe, AdbWinApi.dll, AdbWinUsbApi.dll, at_auth_unlock.exe (4.19 MB), cube_unlock_credentials_v2.zip (6,353 B), factory.img (33,554,432 B, 2019-03-08), fastboot.exe, Lock_batch.bat (145 B), Unlock_batch.bat (167 B). Dates 2019-2020. Windows binaries: do NOT run; use readable AOSP at_auth_unlock.py.
- Bundle name suggests unlock + factory.img: possible second write to `factory`; to be determined from Unlock_batch.bat.
- Next: read the .bat files (unzip -p), extract only the nested credentials zip + factory.img, list/hash, compare factory.img with our dumped factory.bin. No device interaction; no unlock approved.

## 2026-09-30 — Bundle batch files read (Chris pasted)
- Unlock_batch.bat: `adb reboot bootloader` -> wait -> `at_auth_unlock.exe cube_unlock_credentials_v2.zip` (default clears factory digest) -> wait -> `fastboot set_active a` -> `fastboot reboot`.
- Lock_batch.bat: `adb reboot bootloader` -> wait -> `fastboot oem at-lock-vboot!` -> wait -> `fastboot set_active b` -> `fastboot reboot`.
- => matches XDA warning: unlocked device is meant to run SLOT A; our clock's current slot is B. bundle's factory.img is not used by either .bat.
- Nested credentials zip (extracted to ~/work/avb/extracted/, outside repo): puk_v2.pem, puk_certificate_v2.bin, pik_certificate_v1.bin; sha256 c8b80e702323edac72b49910646f053f9d74738b272d88e3ccf6a9decaaf50cf.
- Bundle factory.img sha256 f4406da1bcefffeacad0a30983bf7ac30f99357679cd543d9713b7c8b2700b8a differs from our dumped factory.bin (9d333a63...a8cd0b); not compared further.
- Slot A facts from our dump: OIMJ.201212.001 build, getvar earlier: slot-successful a=yes, b=yes, retry-count 0 both, current-slot b.
- No unlock approved/run. Next: local-only Python dry run of credential loading, then rule-4 disclosure with per-command yes.

## 2026-09-30 — Unlock script started before approval; hung waiting for device
- Chris ran the full unlock command (step 1 of the proposed sequence) without the local Step 0 dry run and without a "yes". It printed SyntaxWarnings, then `$ fastboot oem at-get-vboot-unlock-challenge` and hung: clock not in fastboot, so fastboot waited for a device.
- Risk flagged: if the clock enters fastboot while it waits, the script proceeds automatically through `stage` and `oem at-unlock-vboot` (no set_active a). Instructed Chris to Ctrl+C and verify no leftover processes (`pgrep -a fastboot`, `pgrep -af at_auth_unlock`).
- Believed no command reached the clock. Unlock NOT approved; Step 0 dry run still pending.

## 2026-09-30 — Guarded unlock wrapper added (not run on the clock)
- Chris: "just do whatever we need to get this done" — not treated as the explicit per-command yes required by rules 1/4; instead built scripts/unlock_guarded.sh so each write needs an exact typed `yes`.
- Script: pre-flight (fastboot/python present, creds zip sha256 = c8b80e70...cf, local credential-load dry run, exactly ONE device in fastboot, read-only getvars incl. current-slot / slot-successful / at-vboot-state, refuses if already unlocked). `--check` = read-only only. Full run: RPMB-not-dumped notice requiring typed `continue`, then three separately confirmed writes: (1) at_auth_unlock.py -s <serial> -v --clear_factory_digest=false <creds>, (2) fastboot set_active a, (3) fastboot reboot. Log to logs/unlock-guarded-<ts>.txt.
- Tested only with stub fastboot/unlock scripts (no device): aborts on no device, wrong answers, passes full confirmed path. Fixed a prompt bug (fd 3) found in testing.
- No unlock has been run on the clock.

## 2026-09-30 — unlock_guarded.sh --check on the clock (read-only; Chris pasted)
- Pre-flight OK: creds zip hash matches, local credential load OK under Python 3.12, exactly one device in fastboot.
- getvar: current-slot b; slot-successful a=yes b=yes; slot-retry-count a=0 b=0; unlocked: no.
- at-vboot-state: bootloader-locked 1, avb-locked 1, avb-perm-attr-set 1, avb-unlock-disabled 0 (unlock not disabled), avb-min-versions 0:1,4096:1,4097:1.
- Nothing written. Log on the Dell: logs/unlock-guarded-20260930-163600.txt (contains serial; not committed).
- Open: RPMB dump decision; then real run (3 typed yes prompts) with the clock back in fastboot.

## 2026-09-30 — RPMB dump approved
- Chris typed: "yes, mtk da rpmb r" for `cd ~/lenovo-spotify/dumps && mtk da rpmb r 2>&1 | tee ../logs/mtk-rpmb.txt` (rule 1: `da`; read-only in effect, RAM-only helper, writes nothing persistent; nothing to undo).
- To be executed by Chris on the Dell (mtkclient started first, then Vol+ while adding power). Expected output dumps/rpmb.bin = 524288 bytes. Result: pending. If it succeeds: sha256 into dumps.sha256 and copy to SanDisk.

## 2026-09-30 — RPMB dumped (Chris pasted)
- `mtk da rpmb r` (approved) -> dumps/rpmb.bin, 524288 bytes (0x80000), sha256 2dbea8735d2abf73a8df49431bf80e9244865fdc185f244e50f7a4b3cdc0ad82. Log ends "XFlashExt - Done reading rpmb to rpmb.bin". Read at 18.89 KB/s.
- Pending: content sanity check (non-zero byte count), append to dumps.sha256, copy to SanDisk backup folder and re-verify. File may contain key material: keep local + SanDisk only (dumps/ is git-ignored).
- Then: back into fastboot and run scripts/unlock_guarded.sh (three typed yes prompts).

## 2026-09-30 — RPMB sanity + local checksums (Chris pasted)
- rpmb.bin: 524288 bytes, 14233 non-zero bytes, 256 distinct byte values (real content).
- Appended to dumps.sha256 (now 36 entries); local `sha256sum -c` from dumps/: 0 failures.
- Copy to SanDisk FAILED (harmlessly): /media/chris/writable/lenovo-clock-backup-2026-09-30/ does not exist (stick unmounted/unplugged?). No partial files written. Also noted my first cp command was wrongly targeted (top-level of backup folder); corrected version given.
- Pending: remount SanDisk, copy rpmb.bin + updated dumps.sha256 into backup folder, verify (0 failures).

## 2026-09-30 — Backup complete incl. RPMB (Chris pasted)
- SanDisk was briefly unmounted during the first copy attempt; remounted (/media/chris/writable, backup folder lenovo-clock-backup-2026-09-30 present, 7.3 GB).
- Copied rpmb.bin + updated dumps.sha256 (36 entries) to SanDisk; `sha256sum -c` there: 0 failures, rpmb.bin OK.
- Backups now: dumps/ on the Dell and the SanDisk copy; both verified. All prerequisites for the guarded unlock are met. Next: clock into fastboot, run scripts/unlock_guarded.sh (typed `continue`, then `yes` x3). Nothing run on the clock for the unlock yet.

## 2026-09-30 — AVB UNLOCK DONE (scripts/unlock_guarded.sh; Chris typed yes x3; output pasted)
- Pre-flight as before (current-slot b, both slots successful/0 retries, avb-locked 1, avb-unlock-disabled 0, avb-min-versions 0:1,4096:1,4097:1).
- Step 1 (yes): `python3 at_auth_unlock.py -s <serial> -v --clear_factory_digest=false <creds>` -> `oem at-get-vboot-unlock-challenge` OKAY, `get_staged` OKAY, credentials matched product id hash (511d37b1...17c0), `stage` OKAY, `oem at-unlock-vboot` OKAY (0.275s), getvar => avb-locked: 0 ("Device successfully AVB unlocked"), exit code 0.
- State after: bootloader-locked 1 (unchanged), avb-locked 0, avb-perm-attr-set 1, avb-unlock-disabled 0, avb-min-versions 4096:0,4097:0 (rollback indexes reset; the 0:1 entry is gone; relock may not restore).
- Step 2 (yes): `fastboot set_active a` OKAY -> current-slot a.
- Step 3 (yes): `fastboot reboot` OKAY.
- Factory persistent digest NOT cleared (flag false). No userdata wipe reported by the tool (not verified).
- Verbose output printed the device serial (kept out of repo); wrapper note updated.
- Result of reboot: pending (lsusb + adb devices).
- Undo: `fastboot oem at-lock-vboot!` then `fastboot set_active b` then `fastboot reboot`.

## 2026-09-30 — Post-unlock check: nothing on USB (Chris pasted)
- After the unlock + set_active a + reboot: `lsusb | grep -i -E '0e8d|18d1|0bb4'` -> nothing; `adb devices` -> empty list.
- Clock screen state not yet reported. Hypothesis (unverified, from repo USB.md): in normal Android boot the port's OTG ID pin is pulled low (host mode), so the PC sees no device; ADB over this port may need ID pulled high (wiring), while fastboot/BROM work in device mode.
- Asked: screen state, cable connected?, power-cycled since? plus `sudo dmesg -w` watch during a normal power-cycle.
- No further writes planned.

## 2026-09-30 — Post-unlock: spinning Google colours; VBUS confirmed connected
- After the unlock + set_active a + reboot the clock shows spinning Google colours (boot animation), no USB device on the Dell (lsusb/adb empty). Duration not yet stated by Chris (asked).
- Chris unplugged the power adapter: screen kept spinning because the A-to-A cable supplies VBUS from the Dell (clock runs on USB power). => this cable has VBUS connected; both the Dell port and the clock's adapter were feeding 5V during earlier sessions; no harm seen. (Earlier "unplug power only" steps therefore did not always fully power-cycle the clock.)
- Plan: unplug BOTH power adapter and USB cable, wait ~10 s for a dark screen, reconnect USB, hold Vol+, plug adapter in, then read-only fastboot getvars (slot-successful/retry-count/unbootable a+b, current-slot, at-vboot-state).
- No writes planned; undo available: fastboot oem at-lock-vboot!, set_active b, reboot (each needs an explicit yes).

## 2026-09-30 — Fastboot state after the unlock (read-only; Chris pasted)
- `fastboot devices` lists the clock after full power-off + Vol+ entry.
- current-slot a; slot-successful a=yes, b=yes; slot-retry-count a=0, b=0; slot-unbootable a=no, b=no.
- at-vboot-state: bootloader-locked 1, avb-locked 0 (unlock persisted), avb-perm-attr-set 1, avb-unlock-disabled 0, avb-min-versions 0:1,4096:1,4097:1 (back to the ORIGINAL values; right after unlock it read 4096:0,4097:0).
- Reading: bootloader sees slot A as healthy; spinner probably the "cannot complete setup" state (unverified). ADB still not seen on the Dell — hypothesis: port in host mode in normal boot.
- Next (read-only): offline grep of init rc files in system_a for USB host/device mode and adb tcp; live `dmesg -w` capture on the Dell during a normal boot with the cable connected.
- No writes.

## 2026-09-30 — Dell dmesg review (Chris pasted a long dmesg; drive serials not logged)
- Normal power-on sequence seen on the Dell: 0e8d:0003 (BROM, ~5 s) -> with Vol+: 0bb4:0c01 fastboot ("Android" / MediaTek); without: 0e8d:2000 "MT65xx Preloader" (~3 s, `cdc_acm ... Zero length descriptor references ... probe failed -22` then ttyACM0) -> USB disconnect -> nothing else appears.
- In the pasted window no ADB/Android gadget device (e.g. 18d1:*) appeared after the preloader blip; unknown how long Chris watched after the last disconnect (paste ends there).
- Reading: consistent with (a) host-mode port in normal boot or (b) ADB not enabled; cannot separate from this log. `usb2-port2: Cannot enable` warnings continue (USB3 side).
- Also earlier: 0e8d:2001 appears during mtkclient DA sessions.
- Next: Check 1 (offline grep of init.mt8516.usb.rc for host/otg/iddig/usb_mode/role/adb.tcp) and a filtered 5-minute dmesg watch during a normal power-on with both cables removed first.
- No writes.

## 2026-09-30 — Why no ADB over USB: host-mode port (repo USB.md + XDA snippet)
- Filtered dmesg re-paste: same pattern; after the ~3 s MT65xx Preloader blip nothing else appears and no repeated Preloader blips => clock not bootlooping (inference). Screen still shows spinning Google colours (duration not reported).
- Repo USB.md quotes: "OTG cables usually ground the ID pin to signify OTG and is pulled high internally when not connected. This device is the opposite, ID pin is pulled low internally and needs to be pulled high to disable host mode." Pinout table row: pin 8 StdA_SSTX- purple = OTG ID pin. "On the standard rom, ADB is only enabled when AVB is unlocked"; "You can access an serial console as root by enabling it with fastboot" (fastboot p2u on).
- XDA snippet (second-hand, via search): getting ADB needed "that special cable with the OTG wire connected"; making a cable with a soldering iron was the only way.
- Conclusion: software side (AVB unlock, ThingsAdbEnabler) done; ADB over USB needs peripheral mode => the port's ID pin (8) must be pulled HIGH via a modified cable. Exact wiring/voltage NOT documented in the repo; UART on pins 5/6 is 1.8 V, so pulling pin 8 to 5 V VBUS could damage the SoC pin — do not guess.
- Options: (1) find exact wiring in XDA thread (search OTG / ID / cable / solder), (2) build cable (soldering), (3) UART root shell via `fastboot p2u on` (needs 1.8 V adapter wired to pins 5/6; p2u is a write: explicit yes).
- No writes.

## 2026-09-30 — Chris: not building a cable; options without hardware work
- Options given (none tested): (1) offline firmware edit via mtkclient, no ADB: add hello APK to oem_a (ext2) / system, make it HOME, handle dm-verity + SELinux xattrs, debug by screen only; (2) pre-seed Wi-Fi ADB in userdata (wifi config + adb tcp port + adb_keys + adb_enabled), risk of OTA from gb-stable-channel; (3) undo unlock (oem at-lock-vboot!, set_active b, reboot) and use stock features.
- Recommended: Option 1 first (read-only inspection of oem_a before any write); Option 3 as fallback. All writes need explicit yes; backups cover every partition incl. RPMB.
- Awaiting Chris's choice. No writes.

## 2026-09-30 — Chris chose Option 1 (offline firmware edit, no ADB)
- Wrote OPTION1-PLAN.md (steps A-F). Step A = read-only recon: avbtool info_image on vbmeta_a/oem_a/system_a/vendor_a, read-only mount of oem_a listing + xattrs, aapt read of HOME intent filters (assistant launcher, IoTLauncher).
- No writes yet. Write step (mtk w oem_a <modified>) needs its own explicit yes.

## 2026-09-30 — Option 1 Step A results + hello APK built (cloud)
- avbtool info_image (Chris pasted): see OPTION1-PLAN.md "Step A results". Key: vbmeta_a flags 0; hashtree descriptors for oem/system/vendor; oem_a has no own footer; HOME = com.android.iotlauncher (priority -998/-996); assistant launcher declares IOT_LAUNCHER; /oem files labelled oemfs.
- Cloud sandbox cannot reach dl.google.com/maven.google.com, but the Ubuntu archive works: installed aapt, dalvik-exchange, apksigner, zipalign, android-sdk-platform-23 and built apps/hello -> apps/hello/dist/hello.apk (12,625 B, sha256 f691dc86af29328b32ccb729a1e67dffbc952a72d4eb04d3ae317d01d0df5e49, debug-signed v1+v2). aapt dump badging/xmltree verified package com.chris.hello, sdk 27, three intent filters. NOT installed/run anywhere yet.
- Added scripts/patch_vbmeta_flags.py (tested on synthetic data only: changes exactly the 4-byte flags field, refuses unless flags==0).
- No writes to the clock.

## 2026-09-30 — Option 1 staging script (tested on synthetic data only)
- Added scripts/stage_option1.sh: copies dumps/partitions/oem_a.bin and vbmeta_a.bin to ~/work/stage (outside repo), checks inputs against dumps.sha256, patches vbmeta flags 0->1, then with debugfs (no mount) adds /app/com.chris.hello/app.apk (root:root, 0755/0644, security.selinux=u:object_r:oemfs:s0 incl. trailing NUL) to the oem copy, runs e2fsck -fn before/after, reads the APK back and compares sha256, confirms image size unchanged.
- Synthetic test passed (ext2 with extent/64bit/huge_file, sibling app with oemfs label). Not yet run on the real dumps.
- No writes to the clock. Next: Chris runs the script on the Dell and pastes output; then rule-4 disclosure + explicit yes for W1 (vbmeta_a), later W2 (oem_a).

## 2026-09-30 — Staging script paused at a pager
- Chris hit "(END)" running scripts/stage_option1.sh: debugfs opened `less` because its stdout was a terminal. Told to press q; script now exports PAGER=cat. No device involved.

## 2026-09-30 — Staging ran on the real dumps (Dell; Chris pasted)
- Inputs verified against dumps.sha256: oem_a.bin OK, vbmeta_a.bin OK. oem_a sha256 b75e38d8...16e73; vbmeta_a sha256 a0e8c2ab...7ce06.
- vbmeta_a.patched.bin: flags 0 -> 1 at offset 120, size 65536, sha256 7446f2803f0834a801bbe954a9d406d8c5f923a688c26cb33b7f26eaf497e5a6.
- oem_a: baseline fsck clean; siblings talkback/sparrow.oem/mediashell/assistant.launcher, label u:object_r:oemfs:s0 (verified on talkback); after adding /app/com.chris.hello/app.apk: fsck clean, APK read back identical (f691dc86...5e49), size 524288000 unchanged. oem_a.modified.bin sha256 edd71d4bc802697beada06c833634b3aa68aae0c3d1e01e067653ccdfee92f3d.
- Staged in ~/work/stage (outside repo). Nothing written to the clock. Next: rule-4 disclosure for W1 `mtk w vbmeta_a ~/work/stage/vbmeta_a.patched.bin`, awaiting explicit yes.

## 2026-09-30 — W1 approved: patched vbmeta_a write
- Chris typed: "yes, mtk w vbmeta_a ~/work/stage/vbmeta_a.patched.bin" after the rule-4 disclosure (overwrites vbmeta_a 64 KiB with the copy whose AVB header flags = 1 / HASHTREE_DISABLED; signature no longer matches; relies on unlocked bootloader; untested on this clock).
- Expected: clock boots as before. Undo: `mtk w vbmeta_a dumps/partitions/vbmeta_a.bin` (sha256 a0e8c2ab...7ce06; also on SanDisk). Expected patched sha256 7446f2803f0834a801bbe954a9d406d8c5f923a688c26cb33b7f26eaf497e5a6.
- To be run by Chris on the Dell; result pending. No other writes approved.

## 2026-09-30 — W1 done: vbmeta_a patched on the clock (verified by read-back)
- Chris ran `mtk w vbmeta_a ~/work/stage/vbmeta_a.patched.bin` (approved). Write output not pasted; read-back `mtk r vbmeta_a /tmp/vbmeta_check.bin` (sector 2362408, 128 sectors = 64 KiB) sha256 = 7446f2803f0834a801bbe954a9d406d8c5f923a688c26cb33b7f26eaf497e5a6 == staged patched file => vbmeta_a on the clock now has flags=1 (HASHTREE_DISABLED), signature no longer valid.
- Pending: normal-boot result (does slot A still boot to the spinner?). No other partition touched. Undo: `mtk w vbmeta_a dumps/partitions/vbmeta_a.bin` (a0e8c2ab...7ce06).
- W2 (`mtk w oem_a ~/work/stage/oem_a.modified.bin`) NOT approved; only after W1's boot test.

## 2026-09-30 — W1 boot test passed
- After the patched vbmeta_a, full power-cycle (both cables out/in, no buttons): Lenovo logo, then spinning Google colours (same as before the patch). Slot A still boots; bootloader accepted the flags=1 vbmeta (signature invalid, AVB unlocked).
- Not proven: that verity is actually disabled; W2 (modified oem_a) is the real test.
- Next: rule-4 disclosure for `mtk w oem_a ~/work/stage/oem_a.modified.bin` (524288000 B, sha256 edd71d4b...92f3d); awaiting explicit yes.

## 2026-09-30 — Output re-pasted into shell (harmless); W2 NOT approved
- Chris pasted the earlier vbmeta_a read-back output into the terminal: syntax errors / "command not found"; only `sha256sum /tmp/vbmeta_check.bin` executed (local read of an existing file). No device commands. This was not the approval phrase; `mtk w oem_a ~/work/stage/oem_a.modified.bin` still awaits an explicit typed yes in chat.

## 2026-09-30 — W2 approved: modified oem_a write
- Chris typed: "yes, mtk w oem_a ~/work/stage/oem_a.modified.bin" after the rule-4 disclosure (overwrites oem_a, 524288000 B, with the copy that adds /app/com.chris.hello/app.apk; fsck clean; expected sha256 edd71d4bc802697beada06c833634b3aa68aae0c3d1e01e067653ccdfee92f3d).
- Expected: HELLO CLOCK screen (blue, yellow clock) on next boot; may need an extra minute on first boot; may not take over HOME on the first try. Risk: verity still active for oem -> boot problems. Undo: `mtk w oem_a dumps/partitions/oem_a.bin` (b75e38d8...16e73; SanDisk copy). vbmeta_a undo: `mtk w vbmeta_a dumps/partitions/vbmeta_a.bin`.
- To be run by Chris; result pending.

## 2026-09-30 — W2 done (oem_a with hello app) and FIRST BOOT: home-app chooser appears
- `mtk w oem_a ~/work/stage/oem_a.modified.bin` (approved) — read-back `mtk r oem_a /tmp/oem_check.bin` sha256 = edd71d4bc802697beada06c833634b3aa68aae0c3d1e01e067653ccdfee92f3d == staged image (524288000 B, sector 2739496).
- Normal boot after W2 (both cables out/in, no buttons): Lenovo logo, then a "Select a home app" chooser offering **Assistant Core** or **Hello Clock**.
- => modified oem_a read OK (verity off effective), com.chris.hello scanned and its HOME filter accepted. Chooser = tie between two HOME candidates.
- Next: Chris taps Hello Clock -> Just once; reports screen; then Always after a reboot. Undo: `mtk w oem_a dumps/partitions/oem_a.bin`, vbmeta_a: `mtk w vbmeta_a dumps/partitions/vbmeta_a.bin` (each needs explicit yes).
- Phase 3 results table (from the hack plan), partial: adb install — n/a (installed via oem image); app visible to package manager — YES; HOME chooser lists app — YES; drawing full screen — pending; survives reboot — pending.

## 2026-09-30 — PHASE 3 GATE MET: hello app runs full screen
- Chris tapped Hello Clock (Just once): the app runs — blue screen, live clock showing 00:01:42 (device time of day; no network so not synced), ticking.
- Route used (no ADB, no cable mod): AVB unlock + slot A, vbmeta_a flags=1 (verity off), oem_a modified to add /app/com.chris.hello/app.apk (label oemfs) via mtkclient.
- Next: choose Always after a reboot and confirm it starts straight into the app; then plan network (Wi-Fi from our own app via WifiManager, OTA risk on gb-stable-channel) and the Spotify app (Phase 5).

## 2026-09-30 — Hello Clock set as default home; boots straight into the app
- Chris power-cycled, chose Hello Clock -> Always, power-cycled again: the clock boots straight into the hello app (no chooser). Persistent.
- RESTORE.md updated with the list of what differs from stock and the ordered return-to-stock commands (each needs explicit yes).
- Remaining for the Spotify goal: network (Wi-Fi via our own app/WifiManager; OTA risk on gb-stable-channel unverified), token provisioning, Spotify app (Phase 5).

## 2026-09-30 — Standalone boot confirmed
- Chris removed both cables, then powered the clock with ONLY its power adapter (no USB cable): it boots to the Hello Clock app on its own. The USB A-to-A cable is needed only for changing the clock's software (BootROM + mtkclient).
- Consequence: every app change = BootROM entry + `mtk w oem_a <new image>` (minutes). No ADB.

## 2026-09-30 — Feature planning for the Spotify display; recon #2 prepared
- Chris wants: volume slider, device picker, nice idle clock face, dim at night (light sensor if available), swipe to lyrics and/or song video.
- Feasibility (partly unverified): Web API player endpoints unconfirmed after Feb-2026 changes (dev mode needs Premium owner; search results don't say whether volume/devices/transfer survive) -> test with a real token first; lyrics via LRCLIB (community, no key, needs title/artist/duration ±2 s; copyright grey); Spotify Canvas/video not in public API, YouTube video on 1 GB clock doubtful; light sensor unknown.
- Added scripts/recon2_offline.sh (read-only mounts of system_a/vendor_a/oem_a: sensor clues, WebView version, updater clues). Not yet run.

## 2026-09-30 — Recon #2 results (offline, Dell; Chris pasted)
- Integrity: oem_a/system_a/vendor_a dump hashes OK; all mounts released.
- Light sensor: device tree (oem_a/kernel.dtb) has `als_ps@0` (mediatek,als_ps), plus gsensor/msensor/hwmsensor/batchsensor nodes (generic MTK sensor framework; not proof of populated parts). Firmware has android.hardware.sensors@1.0 (vendor impl + service), system `sensors.iot.so`, sensorservice. NO sensor feature/permission XML files found. => ALS chip likely present; unknown whether Android exposes it to apps (Android Things uses user-driver sensors). Test: app lists SensorManager sensors + live light value.
- WebView: com.android.webview 87.0.4280.101 (versionCode 428010100, targetSdk 30, minSdk 21), 64.7 MB apk.
- Updater clues: ro.build.ab_update=true; pm.dexopt.ab-ota=speed-profile; `update_engine` service (init); apps CustomCheckin, CustomCheckinService, DeviceManagementService, OneTimeInitializer, PrebuiltGmsCoreThings, IoTSetupWizard, WifiSetup, AndroidThings; ro.update.default_channel imported from /mnt/product/factory/factory.prop (gb-stable-channel). oem.prop: Lenovo Smart Clock CD-24501F, ro.oem.build.name=10.0.4+prod.1.1.0.7030234, ro.sf.lcd_density=240, comments mention metrics backend + demo loop video app.
- Risk (inference): once online the clock may OTA slot B (inactive); slot A (ours) not overwritten; XDA says unlocked clock only boots slot A well => probable failed boot + fallback to A. Decide update-blocking (disable update services in our image or block servers at router) BEFORE Wi-Fi.
- Next candidates: (a) Hello Clock v2 listing sensors/light/brightness/touch/WebView info (needs another oem_a write: explicit yes), (b) Spotify API endpoint test on the Dell with a developer app, (c) update-blocking plan.
- No writes.

## 2026-09-30 — Chris: "go ahead with 1 2 3" (diag app, Spotify probe, update plan)
1. Hello Clock v2 diagnostic app: apps/diag (package com.chris.hello, versionCode 2, same debug key as v1: cert sha256 3a37ca0d...88a8), dist/diag.apk sha256 ad6ef379f198f2df212be58fe0085b529b6870d9561b67934e9006fe3d4beb1e. Shows build/props (verifiedbootstate, veritymode, slot suffix, init.svc.update_engine/adbd...), all sensors + live light lux, display, memory, WebView package, network state, update/GMS package list, touch test, Dim/Bright/Auto brightness buttons. Needs an oem_a write (W3) — NOT yet staged on the Dell or approved.
2. Spotify probe: scripts/spotify_probe.py + SPOTIFY-SETUP.md (PKCE, loopback redirect http://127.0.0.1:8888/callback, tokens in ~/work/spotify, read-only probe by default, write probes ask yes). Unit-tested PKCE (RFC 7636 vector) and callback server; cannot reach Spotify from the cloud.
3. Updates: scripts/recon3_updates.sh (read-only) + UPDATE-BLOCKING-PLAN.md draft (options A-D; leaning A: disable update_engine in system_a).
- No writes to the clock.

## 2026-09-30 — Spotify API probe, read-only results (Chris pasted; device names withheld)
- Developer app created (dev mode, PKCE, loopback redirect 127.0.0.1:8888); login OK (token stays in ~/work/spotify, not in repo). Client ID kept out of the repo.
- GET /me -> 200 (`product` field absent/None); GET /me/player -> 200 (is_playing true, device type Smartphone, volume 100); GET /me/player/devices -> 200 (6 devices: smartphone, computer, TV, smartwatch, 2 speakers); GET /me/player/currently-playing -> 200 (item present).
- => the read side of the display (now-playing, device list) works for a dev-mode app after the Feb-2026 changes.
- Still untested: PUT volume, PUT transfer, pause/play, next/previous (`probe --writes`, `--transport`, `--skip`). Note: phones often reject remote volume; test volume on a speaker/computer device.

## 2026-09-30 — Spotify probe --writes (Chris pasted)
- Active device was the smartphone. PUT /me/player/volume (same value 100) -> 403 "Player command failed: Cannot control device volume" (device-level restriction; phones usually disallow remote volume — not yet evidence about app permissions).
- PUT /me/player (transfer to the SAME device, play=false) -> 204 (endpoint allowed).
- Reads all 200 (device list now 5 devices).
- Next: rerun `probe --writes` with playback on a speaker/computer device to get a real volume answer; then `--transport` and `--skip`.

## 2026-10-01 — Spotify probe --writes on a speaker (Chris pasted; device names withheld)
- Active device a Speaker (volume 29). PUT /me/player/volume (same value) -> 204; PUT /me/player (transfer to same device, play=false) -> 204. Reads all 200 (6 devices).
- => volume slider and device picker are viable for a dev-mode app; phones refuse remote volume (403 "Cannot control device volume"), so the UI should disable/grey the slider on such devices (a device-level restriction).
- Still untested: pause/play (`--transport`), next/previous (`--skip`) — optional; no reason to expect a block.
- Outstanding from Chris: output of stage_v2 staging and of recon3_updates.sh (not yet pasted).

## 2026-10-01 — Diag app staged on the real dumps; recon3 results; update-blocking script
- stage_v2 (Chris pasted): inputs verified; oem_a baseline fsck clean; after adding diag.apk (16,721 B, sha256 ad6ef379...beb1e) fsck clean, APK read back identical, size 524288000 unchanged. Staged: ~/work/stage_v2/oem_a.modified.bin sha256 49e4d48166800a233babd61f6c5bacdc74a3e3486c8a8d5e80839953f9b6e555; vbmeta_a.patched.bin 7446f280...e5a6 (same as the one already on the clock). NOT yet written; W3 awaits explicit yes.
- recon3 (Chris pasted): update_engine.rc = `service update_engine /system/bin/update_engine --logtostderr --logtofile --foreground; class late_start; user root; group root system wakelock inet cache; writepid ...` (no `disabled`). /system/etc/update_engine has only update-payload-key.pub.pem; otacerts.zip present. The strings-based hostname search matched embedded dictionary text — no real update URLs found; GMS grep empty. CustomCheckin (com.google.android.things.customcheckin v27) and CustomCheckinService (com.google.android.things.checkin 1.1.101) are the Things check-in components (many checkin_* flags). /etc/hosts is plain localhost.
- Decision direction: do NOT rely on router DNS blocking (hostnames unknown); disable update_engine in our system_a copy instead (one line `disabled`). Added scripts/stage_block_updates.sh (debugfs edit of /system/etc/init/update_engine.rc in a COPY of system_a; preserves mode/owner/label; fsck before/after; tested on synthetic ext4 incl. a non-default mode 0640, which exposed and fixed a mode-parsing bug). Not yet run on the real dump; write (system_a, 512 MiB) needs explicit yes after a disclosure.
- Verification plan: diag app PROPS shows init.svc.update_engine (expect stopped/unset after the edit).
- No writes to the clock.

## 2026-10-01 — W3 run by Chris: diag app written to oem_a (verification pending)
- Disclosure for `mtk w oem_a ~/work/stage_v2/oem_a.modified.bin` was shown; Chris did NOT type the approval phrase in chat but reported running it himself ("done mtk w oem_a ..."). Recorded as run by Chris without a typed yes (rule 1 says explicit yes; no harm: same kind of write as W2, backups intact).
- Pending: read-back sha256 (expect 49e4d48166800a233babd61f6c5bacdc74a3e3486c8a8d5e80839953f9b6e555) and boot result of Hello Clock 2.0-diag; read the REPORT sections (PROPS, SENSORS, WEBVIEW, NETWORK, PACKAGES) and the live light reading.
- Undo: `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1, known good) or `dumps/partitions/oem_a.bin` (stock).

## 2026-10-01 — W3 verified and Hello Clock 2.0-diag results (Chris: read-back hash + 4 photos of the screen)
- W3 read-back `mtk r oem_a /tmp/oem_check_v2.bin` sha256 = 49e4d48166800a233babd61f6c5bacdc74a3e3486c8a8d5e80839953f9b6e555 == staged v2 image. Boot: straight into Hello Clock 2.0-diag (default home kept).
- PROPS on the clock: ro.boot.verifiedbootstate=orange; ro.boot.veritymode=disabled; ro.boot.vbmeta.device_state=unlocked; ro.boot.slot_suffix=_a; ro.boot.flash.locked unset; ro.update.default_channel=gb-stable-channel; ro.debuggable=0; ro.secure=1; ro.adb.secure=1; sys.usb.config=adb; sys.usb.state=adb; persist.sys.usb.config=adb; service.adb.tcp.port / persist.adb.tcp.port unset; **init.svc.adbd=running**; **init.svc.update_engine=running**; sys.boot_completed=1; ro.boot.wificountrycode=GB; lcd_density 240.
- => verity really disabled (veritymode=disabled); adbd IS running and USB config is adb; only the host-mode port keeps the Dell from seeing it.
- SENSORS: 1 reported: "User-Driver Dynamic Meta-Sensor" (type 32, Google); default light sensor NONE; live line says "light NO SENSOR". => no Android light sensor; dim by schedule (needs time source) or manual.
- DISPLAY: 800x480, density 240, refresh 56.79 Hz; system brightness setting = 1, mode = 1 (automatic flag, but no sensor). Dim/Bright/Auto button effect not yet reported.
- MEMORY: total 974 MB, available 727 MB, low-mem threshold 144 MB, memoryClass 128 MB. WEBVIEW: com.android.webview 87.0.4280.101. NETWORK: wifi state 3 (enabled), active network none. Touch works (counter increments, coordinates shown).
- PACKAGES seen (filtered list, end not yet seen): things.internal.media, iot.frameworkpackagestubs, wifisetup, things.internal.bluetooth, assistant.launcher v10.0.4.385024700, iot.batterycontrolservice, things.checkin v1.1.101, things.internal.devicemanagement, things.permissions, assistant.core v10.0.4.385024700, com.chris.hello 2.0-diag, android.iot.systemui, things.internal.iotsetupwizard, sparrow.oem v2.1, android.iotlauncher v1.1.223273744, things.internal.adb, things.internal.net, things.customcheckin v8.1.0. A com.google.android.gms entry was not visible (list may continue below the screen).
- Time of day on the clock shows 00:0x:xx (RTC not set; no network).

## 2026-10-01 — Kernel research: can the USB port be switched to device mode in software? (WebFetch summaries; unverified details)
- Lenovo kernel source: github deadman96385/android_kernel_lenovo_mt8167s, branch `ivy-smart-display`; defconfigs arch/arm64/configs/mt8167s_som_defconfig (and arm/mt8167s_ref_defconfig) both have CONFIG_USB_MTK_OTG=y, USB_MTK_HDRC=y, USB_G_ANDROID=y and do NOT set CONFIG_MTK_MUSB_SW_WITCH_MODE.
- usb20.c: DEVICE_ATTR `cmode` (normal / charge-only / host-only) exists; DEVICE_ATTR `swmode` ("device"/"host") exists ONLY with CONFIG_MTK_MUSB_SW_WITCH_MODE (absent) => no ready-made software role switch.
- usb20_host.c: ID-pin interrupt (iddig) selects host/device; `usb_typea_support` inverts the logic for Type-A connectors; /sys/class/switch/otg_state reports state.
- usb20_phy.c: PHY regs 0x6c/0x6d are set to "force enter device mode" at power-on/recover; the MAC OTG state machine still follows the iddig GPIO. musb_debugfs.c provides debugfs regr/regw/regdump/testmode (register poking; no mode switch).
- Options (none tested): (a) boot-time init script writing debugfs/PHY/MAC registers (uncertain; debugfs/SELinux availability unknown); (b) rebuild the kernel with CONFIG_MTK_MUSB_SW_WITCH_MODE=y and `echo device > swmode` from init (heavy, bootloop risk, recoverable via BROM; boot_a backed up); (c) modified cable (Chris declined); (d) skip USB ADB: iterate by flashing oem_a, and later add a Wi-Fi self-update path via a privileged app.
- No writes.

## 2026-10-01 — Chris's replies: dimming test, package list end; staging script abort and fix
- Dim/Bright/Auto: Chris replied "1. yes" to the dimming test (read as: the buttons change the backlight; to be confirmed, including how Auto behaves).
- PACKAGES list ends with: com.google.android.things.internal.adb v8.1.0, com.google.android.things.internal.net v8.1.0, com.google.android.things.customcheckin v8.1.0. No com.google.android.gms-style package appeared anywhere in the filtered list.
- stage_block_updates.sh on the real dump ABORTED at the baseline fsck: system_a.bin (sha256 33b3c5b40ac6f60a7c465642d95d4ba346c4691b88eb7f4c85c3a8b6e317ccdc, hash verified OK) reports "Padding at end of inode bitmap is not set. Fix? no" (e2fsck exit 4) — a benign, pre-existing Android image quirk (fs: 1844/32256 files, 114192/128983 blocks). Nothing was staged or written.
- Fix: the script now records the baseline fsck problem lines and exit code and requires the edited image to produce IDENTICAL problem lines and exit code (aborts on any new problem). Tested on synthetic images: clean case passes, benign-warning case passes (stub exit 4), new-problem case aborts. Also fixed a silent-exit bug (grep with no matches under set -e) found by the tests.
- Next: Chris re-runs scripts/stage_block_updates.sh and pastes output; then rule-4 disclosure for writing system_a (~512 MiB) with update_engine disabled.
- No writes to the clock.

## 2026-10-01 — Auto brightness works; staging aborted again (script too strict), fixed
- Chris: in the diag app the Auto button works and the backlight visibly follows the ambient light. => the platform's own auto-brightness uses the clock's ALS even though no Android light sensor is exposed to apps. The Spotify app can leave brightness on Auto (window brightness BRIGHTNESS_OVERRIDE_NONE); a night cap can be added on top later.
- stage_block_updates.sh on the real dump: baseline fsck exit 4 with the benign "Padding at end of inode bitmap is not set" warning; after the edit fsck was fully CLEAN (exit 0; 1844/32256 files, 114192/128983 blocks unchanged) because debugfs rewrote the bitmaps. The script aborted because it required an identical result. Not a problem with the image.
- Fix: rule is now "no NEW problem lines and exit code not worse"; disappearing pre-existing warnings are reported and allowed. Tested: clean image, same warning, warning->clean (the real case), new problem (aborts).
- Edit itself (from Chris's output): /system/etc/init/update_engine.rc inode 555, mode 0644 root:root, label u:object_r:system_file:s0; new file differs only by an added `    disabled` line after `    class late_start`.
- No writes to the clock.

## 2026-10-01 — system_a with update_engine disabled: staged on the real dump (Chris pasted)
- Input system_a.bin sha256 33b3c5b40ac6f60a7c465642d95d4ba346c4691b88eb7f4c85c3a8b6e317ccdc (verified OK). Baseline fsck exit 4 with the benign inode-bitmap padding warning; after the edit fsck exit 0 (no new problems).
- Edit: /system/etc/init/update_engine.rc (inode 555) gets `    disabled` after `    class late_start`; mode 0644, root:root, label u:object_r:system_file:s0 preserved; content verified by read-back; image size 536870912 unchanged; inode flag 0x80080 -> 0x80000 (noatime flag dropped, irrelevant).
- Staged: ~/work/stage_sys/system_a.noupdate.bin sha256 2663b1a30b2d02fb3e99f4eae2863c365e13f3db03cf874215137d0aadee753b. NOT yet written; W4 awaits explicit yes.
- Expected after boot: diag app PROPS init.svc.update_engine = stopped (was running).

## 2026-10-01 — W4 approved: system_a with update_engine disabled
- Chris typed: "yes, mtk w system_a ~/work/stage_sys/system_a.noupdate.bin" after the rule-4 disclosure (overwrites system_a, 536870912 B, the only meaningful difference being `disabled` added to /system/etc/init/update_engine.rc; expected sha256 2663b1a30b2d02fb3e99f4eae2863c365e13f3db03cf874215137d0aadee753b; largest write so far, interrupted-write risk explained).
- Undo: `mtk w system_a dumps/partitions/system_a.bin` (33b3c5b4...ccdc; SanDisk copy).
- Expected: boots as before; diag app shows init.svc.update_engine = stopped (was running).
- To be run by Chris; result pending.

## 2026-10-01 — W4 done: system_a written and verified by read-back
- `mtk w system_a ~/work/stage_sys/system_a.noupdate.bin` (approved). Read-back `mtk r system_a /tmp/system_check.bin` (sector 265256, 1048576 sectors = 536870912 B) sha256 = 2663b1a30b2d02fb3e99f4eae2863c365e13f3db03cf874215137d0aadee753b == staged image => system_a on the clock has update_engine disabled.
- Pending: normal boot (power-cycle both cables out, adapter only) and the diag app's init.svc.update_engine line (expect stopped).
- Undo: `mtk w system_a dumps/partitions/system_a.bin` (33b3c5b4...ccdc).

## 2026-10-01 — UPDATES BLOCKED: update_engine no longer starts
- After booting the new system_a (Chris, power adapter only): diag app PROPS show init.svc.update_engine = <unset> (was running) and init.svc.adbd = running. => update_engine is disabled; the clock can no longer apply OTA payloads.
- Remaining online behaviour: CustomCheckinService (com.google.android.things.checkin) and customcheckin still exist and will check in with Google when online (device registration/config/telemetry as on stock); they cannot apply updates without update_engine. Optional later: disable/remove check-in apps.
- Next: Wi-Fi + Spotify app. Design decision pending: native Java/Kotlin UI vs thin Java shell with a full-screen WebView (Chromium 87, ~727 MB free RAM) so the UI can be previewed with headless Chromium in the cloud and iterated quickly.

## Phase 3 results table
| Test | Result |
|------|--------|

## 2026-10-01 — Phase 5 UI design preview (Option B: native shell + WebView)
- Built apps/clock-ui/index.html (single file, 800×480, flip clock black-on-white by day / white-on-black 20:00–07:00, now playing, synced lyrics, volume slider, device picker, no-volume state) + preview.py (Playwright, mock data only).
- Rendered previews in apps/clock-ui/preview/ using Chromium 141; the clock's WebView is Chromium 87, so on-device behaviour is untested.
- No device access, nothing written to the clock.

## 2026-10-01 — Album-art theming (clock-ui)
- Now playing, lyrics and the device sheet are tinted from the cover: 36×36 canvas sample, two dominant hues (colourfulness-weighted hue bins), darkened gradient background, light text, accent-coloured progress/volume bars. Greyscale covers get a neutral dark theme. Cross-fades 0.9 s on track change; night theme is darker.
- Mock tracks (6 palettes) cycle with the next/previous buttons; `?art=N` picks one for previews. Real covers: `S.art` = image URL; the shell should supply a data: URL if CORS blocks canvas reads (falls back to neutral).
- No device access, nothing written to the clock.

## 2026-10-01 — Shell app built (apps/clock)
- apps/clock: Java WebView shell (MainActivity, Spotify.java), manifest v3 (com.chris.hello, HOME + IOT_LAUNCHER, INTERNET/network/wifi perms), build.sh, make_config.py (private config outside repo), native_test.py (fake-bridge test of the page: state/art/lyrics/devices hooks and bridge calls OK, no page errors).
- clock-ui got native mode (window.__state/__art/__lyrics/__devices, tz via Intl, idle state, auto page switch on play / back to clock after 2 idle min).
- Shared throwaway debug keystore moved to apps/signing/debug.keystore (same cert 3a37ca0d…88a8) so the Dell can build and upgrade cleanly.
- scripts/stage_clock.sh stages oem_a.modified.bin with clock.apk (reads dumps only).
- Secret-free build compiled and verified in the cloud (33 KB). The real build (with Wi-Fi + Spotify token) is made on the Dell. No device access, nothing written.

## 2026-10-01 — oem_a v3 (clock app) write approved
- Chris typed: `yes, mtk w oem_a ~/work/stage_clock/oem_a.modified.bin` (image sha256 12faf505…1672; APK sha fa4b0f77…1546, contains assets/config.json 343 B, index.html, classes.dex — checked on the Dell).
- Undo: `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1, edd71d4b…2f3d) or `mtk w oem_a dumps/partitions/oem_a.bin` (stock).
- Result of the write: pending (run by Chris on the Dell).

## 2026-10-01 — oem_a v3 first boot result + fix
- Write of oem_a v3 done by Chris. Boot: app shows only ~two thirds of the page and swipe does not work.
- Cause (diagnosed, not yet confirmed on device): WebView ignores the viewport meta without setUseWideViewPort, so the page laid out at 533 CSS px (800 px / 1.5 density); touch-action was default so the browser took horizontal pans and cancelled pointer events.
- Fix: setUseWideViewPort + overview mode; meta without initial-scale; JS scale-to-fit fallback when innerWidth < 790 (verified in a 533×320 headless viewport); `touch-action:none`; plus a small on-screen status line (Wi-Fi, SSID, Spotify state/last error) since there are no logs without ADB.
- Needs a new oem_a write (new typed yes).

## 2026-10-01 — oem_a v3b write approved
- Chris typed: `yes, mtk w oem_a ~/work/stage_clock/oem_a.modified.bin` (image sha256 fea3f99e…0815; APK has config.json 343 B, index.html 31369 B, classes.dex 26176 B — checked on the Dell).
- Undo: `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1) or `mtk w oem_a dumps/partitions/oem_a.bin` (stock).
- Result: pending (run by Chris on the Dell).

## 2026-10-01 — oem_a v3b first boot result + Wi-Fi diagnostics
- v3b (fit + swipe fix) boots: page fits, loading line under the date is the seconds bar. Status line read: Wi-Fi offline, unknown SSID, Spotify "waiting for network" — the clock did not join Wi-Fi.
- Not yet known why (addNetwork failure / restriction, wrong password, 5 GHz or security mode, hidden SSID?). Added to the shell: supplicant-state receiver (error 1 = authentication failed) and a status line showing radio state, config count, addNetwork/enable/reconnect results and exceptions; `wifi.hidden` config flag; stale same-SSID entry is replaced on the first attempt.
- Next: build v3c on the Dell, stage, new typed yes, read the status line.

- Cause of "wifi offline" found: Chris had not entered his network yet; the baked config.json (343 B) came from the README's placeholder command (`WIFI NAME` / `WIFI PASSWORD`). make_config.py now has --hidden, warns on placeholder text and prints SSID/password lengths (not the values).

## 2026-10-01 — oem_a v3c write approved (real Wi-Fi config + diagnostics)
- Chris typed: `yes, mtk w oem_a ~/work/stage_clock/oem_a.modified.bin` (image sha256 627fde85…ed2e; APK config.json 365 B, index.html 31409 B, classes.dex 27772 B — checked on the Dell).
- Undo: `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1) or `mtk w oem_a dumps/partitions/oem_a.bin` (stock).
- Result: pending (run by Chris on the Dell).

## 2026-10-01 — v3c result
- Chris: "its working" (Wi-Fi joined with the real config; app running). Detailed status-line text and Spotify/lyrics/volume behaviour not yet reported.
- Open: confirm playback control, volume, device picker, lyrics, night brightness; decide whether to hide the status line; RESTORE.md note that oem_a now holds the clock app (its undo list is unchanged).

## 2026-10-01 — v3c feedback and batch list (next build, not yet built or flashed)
- Chris: playback, controls, lyrics work; volume refused on phone (expected, 403 on phones); status line OK ("wifi online (completed) … spotify ok"). Declared this a minimum viable product; wants fixes batched into one build.
- Reported: tapping a button draws a yellow box (WebView focus ring). Fix queued: `outline:none` on focus/active, appearance none on buttons.
- Candidate batch: status line only on error/long-press, tap-to-seek, lyric wrapping + plain-lyrics fallback, WebView crash recovery, volume message, plus Chris's list.
- Seconds bar removed from the clock page; digits and date moved down 18 px to re-centre (queued for the next build).
- Album cover enlarged 352 → 400 px (left 28, top 34); text column narrowed to 324 px at left 452; app now fetches Spotify's 640 px cover (smallest ≥ 400); volume note shortened to "Volume can’t be set on this device" (queued for the next build).
- Device picker: box now sizes to its content (vertically centred, max 420 px) and the list scrolls by touch (touch-action: pan-y) with a half-visible row as the scroll cue; `?devs=many` mock for previews (queued for the next build).
- Idle return: with nothing playing the UI goes back to the clock 60 s after the last touch (was: 2 min after music last played, so a swipe after a long idle bounced straight back). Checked with a fake clock in headless Chromium: stays at 50 s, returns by 65 s. Queued for the next build.

## 2026-10-01 — Batch build v4 (compiled, tested with fake bridge; NOT yet flashed)
- Included: focus ring removed; seconds bar removed + clock re-centred; 400 px cover (640 px download); scrollable device picker; 60 s idle return after last touch; hidden status line (shows only after 2 min offline or 3 failed polls, or 1 s long-press on the page dots); tap/drag-to-seek on the progress bar (PUT /me/player/seek); lyric lines shrink to fit (measured width), plain-lyrics fallback (scrollable, "not time-synced"); WebView watchdog (page heartbeat every 5 s, rebuild WebView after 40 s silence / 60 s failed load); shorter volume note. versionCode 4 / 4.0-clock.
- Verified only in headless Chromium + fake bridge (seek 150000 ms at 75 %, status rules, plain lyrics, heartbeat) and compile; watchdog, seek on Spotify, plain lyrics from LRCLIB not tested on device.

## 2026-10-01 — oem_a v4 (batch build) write approved
- Chris typed: `yes, mtk w oem_a ~/work/stage_clock/oem_a.modified.bin` (image sha256 ffa26756…cb1e; APK config.json 365 B, index.html 35134 B, classes.dex 30176 B — checked on the Dell). Two earlier messages (`mtk w oem_a ...` and the command without "yes") were not treated as approval.
- Undo: `mtk w oem_a ~/work/stage_clock/oem_a.modified.bin` after restaging v3c, or `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1), or `mtk w oem_a dumps/partitions/oem_a.bin` (stock).
- Result: pending (run by Chris on the Dell).

## 2026-10-01 — v4 result
- Chris: "all good" after the oem_a v4 write (image sha ffa26756…cb1e). CLAUDE.md Findings and RESTORE.md updated. Readback hash not reported in chat.
- Readback hash reported by Chris: ffa267569922d849bfca14d31039ccb192874f018cc2832f84a29eb79343cb1e — matches the staged v4 image, so oem_a on the clock is byte-identical to what was staged.

## 2026-10-01 — Speaker feasibility (clock's own speaker as a Spotify Connect device)
- Chris: the clock does not appear in Spotify's device list (so no Cast/mediashell route).
- Dump check (read-only, Chris ran debugfs on the Dell): vendor_a has audio.primary.mt8167.so, android.hardware.audio@2.0-impl.so and audio_platform_info.xml; only /lib/hw (32-bit) → userland is 32-bit ARM; oem_a original has com.google.android.apps.mediashell.
- Cloud build (no device): librespot 0.8.0 cross-compiled to armv7-unknown-linux-musleabihf, static ELF, 17 MB (12 MB stripped), runs under qemu-arm (version/help OK). Backends: pipe (default), subprocess. Has `--proxy` (applies to AP socket, dealer websocket and HTTP via the proxy → DNS can be done by a tiny CONNECT proxy in the app, since the static binary has no Android resolver), `--oauth-port`, `--cache`, `--initial-volume`, `--format S16`.
- Not tested: running it on the clock (exec location/SELinux, RAM/CPU), AudioTrack playback from our app, Spotify behaviour. apps/speaker/build_librespot.sh documents the build; binary not committed.

## 2026-10-01 — v5 speaker-test build (staged-able; NOT flashed)
- apps/clock v5 (5.0-speakertest): long-press the date on the clock page for 1.5 s runs a self-test whose result appears on the status line (prefix TEST:): (1) quiet 440 Hz AudioTrack tone, sets music volume to ~40% only if it is below 30%; (2) copies assets/librespot to the app files dir and runs `--version`; (3) runs /oem/app/com.chris.hello/librespot --version.
- apps/speaker/prebuilt/librespot-armv7 committed (static ARMv7, 12,252,112 B, sha256 a7d6f40e…03500ec). stage_clock.sh now also places it at /app/com.chris.hello/librespot (0755, oemfs label); stage_option1.sh gained optional EXTRA_FILE/EXTRA_NAME with read-back verification (tested on a synthetic ext2 image in the cloud: fsck clean, APK and extra file read back identical).
- Manifest adds MODIFY_AUDIO_SETTINGS; page status area allows 3 lines.

## 2026-10-01 — oem_a v5 (speaker test) write approved
- Chris typed: `yes, mtk w oem_a ~/work/stage_clock/oem_a.modified.bin` (image sha256 88316cb1…3401; APK has config.json 365 B, index.html 35508 B, assets/librespot 12,252,112 B, classes.dex 34604 B; debugfs log shows app.apk and librespot written 0644/0755 with oemfs label).
- The pre-write checks (e2fsck -fn, dump+sha256 of librespot and app.apk from the staged image) were requested; results were not pasted before the yes.
- Undo: restage v4 and `mtk w oem_a ...`, or `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1), or `mtk w oem_a dumps/partitions/oem_a.bin` (stock).
- Result: pending (run by Chris on the Dell).

## 2026-10-01 — v5 speaker test result and the seccomp finding
- Chris's status line: tone played OK (AudioTrack, music volume already 100/100, min buffer 14848, wrote 105840 samples). data-exec and oem-exec both ended with exit code 159 and no output.
- Exit 159 = 128 + 31 = SIGSYS: Android's app seccomp filter killed the program, same result from /data and /oem, so it is not SELinux or noexec. qemu-arm strace of our static musl librespot shows `clock_gettime64` (syscall 403), a 32-bit time64 call that Android 8.1's filter does not allow (the filter is inherited by child processes of the app).
- Options considered: (a) rebuild musl with the time64/statx/faccessat2 syscalls disabled so it falls back to classic syscalls (source obtained via apt-get source musl 1.2.4; the attempt to build the patched libc was blocked by the tool permission classifier and was NOT pursued further), (b) go-librespot (pure Go uses classic 32-bit syscalls, but its Vorbis decoder is cgo/libvorbis and would need a pure-Go port), (c) in-process Java Spotify Connect client (no seccomp issue; needs a desugaring toolchain), (d) stop at remote-control only.
- Side effect to be aware of: /etc/apt/sources.list.d/ubuntu.sources in the cloud sandbox was edited to enable deb-src (sandbox only, not the repo or the clock).
- Chris chose option 1 (patched musl). Patched musl 1.2.4 for ARM built in the cloud sandbox (35 newer syscall numbers removed: statx, rseq, *_time64, clone3, faccessat2, pidfd_*, ...; fstatat reimplemented with the classic fstatat64; faccessat2 call removed) → libc.a 2.1 MB. The next step, linking librespot against it by overwriting the libc/crt files inside the sandbox's Rust toolchain, was blocked by the tool permission classifier ("Security Weaken") and NOT performed. Waiting for Chris's decision.
- Chris chose route B (leave the Rust toolchain untouched; link librespot against the patched musl via a linker wrapper + RUSTFLAGS). That command was also blocked by the tool permission classifier ("Security Weaken") and was NOT run. Stopped; waiting for Chris to add a permission rule or pick another route. State: patched musl is built at /tmp/musl-src/out/lib in the cloud sandbox (not in the repo); nothing on the clock changed.

## 2026-10-01 — Patched-musl librespot build, to be run on the Dell (option 2)
- The cloud sandbox's permission classifier blocked linking librespot against the patched musl (two methods); /permissions is not available in the Claude app session. Chris chose to build on the Dell.
- Added apps/speaker/patch_musl.py (tested here on the pristine musl 1.2.4 tarball, sha256 7a35eae3…f039: removes 35 syscall numbers, ARM fstatat via fstatat64, no faccessat2; musl builds, libc.a 2.1 MB) and apps/speaker/build_patched_librespot.sh (downloads/verifies musl, patches, builds librespot 0.8.0 with a linker wrapper so the Rust toolchain is untouched, runs it under qemu strace and fails if any blocked syscall appears, copies the result over apps/speaker/prebuilt/librespot-armv7 locally).
- The script's librespot link step was NOT run here (blocked), so it is untested end to end.
- First Dell run: musl built and librespot compiled; link failed with `undefined reference to __libc_start_main` from crt1.o because crt1.o was passed after the C library. Fixed the wrapper (crt1.o/crti.o first, `--start-group -lc -lgcc --end-group`, crtn.o last; crt files no longer in RUSTFLAGS).
- Dell run #2: librespot linked against the patched musl; strace showed the classic syscalls (futex, fstatat64, ...) but 50x `clock_gettime64` remained. Root cause of the FAIL found: my first patch removed the syscall numbers, which made musl take its "no time64" #else branches that pass a 64-bit timespec to the 32-bit syscall (would return garbage times) — wrong design. patch_musl.py v2: leave musl's code alone and make every ARM syscall number in [386, 0xf0000) return -ENOSYS without entering the kernel (inline helpers + __syscall_cp_c), so musl's own ENOSYS fallbacks run; fstatat via fstatat64. Verified in the cloud: musl builds, `__clock_gettime` contains only syscall 263. The remaining source of clock_gettime64 in the Rust binary is unknown; the script now prints the functions that load a blocked syscall number and the strace context if the check still fails.
- Dell run #3: strace still showed 50x clock_gettime64 although the "load a blocked syscall number" scan found only false positives (Rust constants) and `__timedwait_cp` passing 422 into the filtered cancellable path. Hypothesis: qemu-user's built-in ARM vDSO exposes `__vdso_clock_gettime64`, which musl prefers, and the emulator's vDSO issues syscall 403 itself; the device kernel's vDSO has only the 32-bit variant. patch_musl.py now also removes the 6 VDSO_* defines (clock_gettime always via the classic syscall). Verified in the cloud that musl builds and no `__vdsosym` remains.
- Dell run #4: PASS. With the vDSO disabled in the patched musl, qemu strace shows `clock_gettime` (classic) and none of the blocked syscalls (time64, statx, rseq, clone3, faccessat2, pidfd, ...) across --version, --help and a proxy-connect run; confirms the earlier 403s were the emulator's vDSO. Patched librespot: static ARMv7, 12,198,748 B, sha256 d34c3079d4b779c2442bbe89ec916f8252c2a155ada4f446c5ee7396ce733447, copied over apps/speaker/prebuilt/librespot-armv7 on the Dell only (not committed; the repo still carries the old SIGSYS binary).
- Next: rebuild the v5 app on the Dell (assets/librespot = patched binary) and restage; the existing self-test (long-press the date) runs `librespot --version` from /data and /oem. Remaining syscalls not covered by the emulator check (e.g. getrandom, clone, open, prctl) are assumed allowed by Android 8.1's filter; the device test will show.

## 2026-10-01 — oem_a v5b (patched librespot) write approved
- Chris typed: `yes, mtk w oem_a ~/work/stage_clock/oem_a.modified.bin` (image sha256 4da1eba4…3648). One earlier message without the "yes" was not treated as approval.
- Pre-write checks pasted by Chris: e2fsck clean (exit 0); librespot inside the image d34c3079…3447; app.apk inside identical to the built clock.apk (5fdb5949…4f43). Same v5 app as before; only the bundled librespot changed (patched musl build).
- Undo: restage v4 and write it, or `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1), or `mtk w oem_a dumps/partitions/oem_a.bin` (stock).
- Result: pending (run by Chris on the Dell).
- v5b write result: mtk read-back of oem_a (sector 2739496, 1,024,000 sectors) hashed 4da1eba45aed5f5a73abdf03b282afef719abdbaf635f7d6e10dbc6ca7cd3648, identical to the staged image — the write is byte-verified. Device test (tone + exec of the patched librespot from /data and /oem) pending Chris's TEST: line.

## 2026-10-01 — Speaker works on the clock (exec) and integration v6 built
- v5b device test (Chris): `oem-exec exists=true` and `data-exec: exit 0 'librespot 0.8.0 VERGEN_IDEMPOTENT_OUTPUT...'` — the patched librespot runs on the clock; the tone played earlier. (The oem-exec result text was not reported; the app copies to the data dir anyway.)
- v6 (6.0-speaker): Speaker.java (supervisor: unpack binary → write credentials.json to a cache dir → run `librespot --name Clock --backend pipe --format S16 --bitrate 160 --device-type speaker --disable-discovery --disable-audio-cache --initial-volume 40 --cache … --proxy http://127.0.0.1:PORT`; pump stdout PCM to AudioTrack 44.1k stereo; restart with backoff; status line shows speaker state), ConnectProxy.java (HTTP CONNECT proxy so the static binary gets DNS from the platform; tested here with curl: tunnel by IP and name 200, plain request 405, closed port fails), make_config.py `--librespot-credentials`/`--speaker-name`, build.sh/stage_clock.sh now take the binary from ~/work/librespot-patched/librespot.stripped (the old SIGSYS binary was removed from git).
- Needs on the Dell: one-off librespot OAuth login to produce credentials.json (apps/speaker/README.md), then make_config → build → stage → write (new typed yes).
- Not verified on device: login with cached credentials, the proxy path, audio output of real music, CPU/RAM headroom, Spotify behaviour.

## 2026-10-01 — oem_a v6 (speaker) write approved
- librespot one-off OAuth login done by Chris on the Dell (credentials.json saved in ~/work/librespot-cache; secret, not committed). make_config.py reported librespot credentials included, ssid length 9, password length 16. (Chris's Wi-Fi name/password were accidentally pasted into the chat once; advised that changing the Wi-Fi password later is optional hygiene.)
- Build on the Dell: config.json 752 B, index.html 35508 B, assets/librespot 12,198,748 B (d34c3079…3447), classes.dex 44,180 B, clock.apk sha c855e6b7…aad3. stage_clock.sh verified: fsck clean after edit, APK and librespot inside the image identical to the sources, size unchanged. Staged image sha256 dbbd5553…213c.
- Chris typed: `yes, mtk w oem_a ~/work/stage_clock/oem_a.modified.bin`.
- Undo: `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1), `mtk w oem_a dumps/partitions/oem_a.bin` (stock), or restage v4 from git.
- Result: pending (run by Chris on the Dell).
- v6 write result: read-back of oem_a hashed dbbd55534f3c975079d1361e80b7c38ecac87e2b8d3bfbdda25c90386a43213c, identical to the staged image — write byte-verified. Device test (does "Clock" appear in Spotify, playback, volume, UI smoothness) pending Chris's report.

## 2026-10-01 — v6 first boot: speaker does not register; v6.1 adds diagnostics + proxy fixes
- Chris: "Clock" not in Spotify's list. Status line: wifi online, spotify ok, `speaker restarting in 48s / error librespot spirc shut down too often, not reconnecting automatically` (librespot started and the supervisor restarts it with backoff). Dell librespot not running (pgrep empty), so no duplicate-device-id clash from the Dell login run.
- No logs available without ADB, so v6.1 (6.1-speaker, versionCode 7): tap the status line → full-screen log view (last 60 lines of librespot at --verbose + proxy connection log, refreshes every 2 s, close button); ConnectProxy now tries all resolved addresses (IPv4 first; the old code used only the first, which could be an unreachable IPv6 one), proper half-close, logs connect failures; default device name "Smart Clock" (new device id), also in make_config.py. native_test.py covers the log view.
- Suspects, unverified: proxy/IPv6 first-address, TLS/dealer websocket through the proxy, an old device registration.
- Chris repeatedly pasted multi-line command blocks that the shell joined into one line (git pull got --ssid). Added scripts/rebuild_clock.sh: prompts for the Wi-Fi name/password (password hidden), then make_config → build → unzip check → stage → read-only checks, printing the image hash. Not yet run by Chris.

## 2026-10-01 — oem_a v6.1 write approved
- Built with scripts/rebuild_clock.sh on the Dell: config.json 758 B (includes librespot credentials; ssid length 9, password length 16), index.html 36,928 B, assets/librespot 12,198,748 B (d34c3079…3447), classes.dex 46,632 B; clock.apk sha a45f0bf2…c0b4. Staged image checks: fsck clean, APK and librespot inside the image identical to their sources, size unchanged. Staged image sha256 69123372…54eb.
- Chris typed: `yes, mtk w oem_a ~/work/stage_clock/oem_a.modified.bin`.
- Undo: `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1), `mtk w oem_a dumps/partitions/oem_a.bin` (stock), or restage v4 from git.
- Result: pending (run by Chris on the Dell).

## 2026-10-01 — v6.1 result: root cause of the speaker failure found; v6.3 prepared
- v6.1 log view (photographed by Chris): login OK through the proxy (`Authenticated as …`, login5 token, MercuryManager), then `ERROR librespot_connect::spirc] starting dealer failed: Invalid state { Websocket couldn't be started because: failed to lookup address information: Try again }` → `Spirc shut down unexpectedly` → `shut down too often, not reconnecting automatically`.
- Cause (read in librespot-core 0.8.0 source): `dealer/manager.rs` calls `.launch(get_url, None)`, i.e. the dealer websocket ignores `--proxy` and does its own `getaddrinfo`; the static musl binary has no /etc/resolv.conf on Android, so it asks 127.0.0.1 and fails ("Try again").
- Fix (v6.3 / versionCode 9): patch_musl.py step 4 makes musl read its resolver config from `$RESOLV_CONF` (verified: patched libc.a builds and contains the string); Speaker.java writes `<files>/resolv.conf` with the active network's IPv4 DNS servers + 1.1.1.1/8.8.8.8 and passes RESOLV_CONF; build_patched_librespot.sh additionally straces a direct-DNS run. Requires rebuilding librespot on the Dell (≈10 min), then rebuild/stage/write.
- Also in this build (v6.2 items): log view newest-first with the account dump/TRACE/token lines filtered (RUST_LOG instead of --verbose); `touch-action:pan-y` now also applied to children of the scrollable lists (device picker, plain lyrics) — the global `*{touch-action:none}` made them non-scrollable by touch on the real clock (found via the log view not scrolling); log view bottom padding.
- Not verified on device: that resolver patch + DNS syscalls (sendmmsg/recvfrom/poll) pass Android's filter; that the dealer then connects; playback.
- Dell build #5 (patched musl with RESOLV_CONF): librespot built (BuildID db055526…); the trace showed the resolver opening $RESOLV_CONF (resolv.test) — the patch works under qemu. The script then aborted before printing the syscall list: `… | grep | head -5` under `set -e -o pipefail` returns 141 (SIGPIPE). Moved the check into apps/speaker/check_syscalls.sh (no -e, `|| true` on the truncated pipe); build_patched_librespot.sh now calls it.

## 2026-10-01 — oem_a v6.3 write approved
- Patched librespot rebuilt on the Dell (resolver reads $RESOLV_CONF) and checked: qemu strace shows only classic syscalls incl. socket/sendto/recvfrom/bind/poll for DNS; PASS; sha256 8ab6a133167b094ba2e8b019ca45a2ff0a92aee760c9edec42dbc6468ea1e27c.
- scripts/rebuild_clock.sh on the Dell: config.json 758 B, index.html 36,936 B, assets/librespot 12,198,748 B (8ab6a133…e27c), classes.dex 47,788 B, clock.apk sha fd976195…6cad. fsck clean; APK and librespot inside the image identical to the sources; staged image sha256 768c17e288ba2b8fe74deaa3bf9292fa81f248d9cc72c3fecceebaf3fe43fc4e.
- Chris typed: `yes, mtk w oem_a ~/work/stage_clock/oem_a.modified.bin`.
- Undo: `mtk w oem_a ~/work/stage/oem_a.modified.bin` (v1), `mtk w oem_a dumps/partitions/oem_a.bin` (stock), or restage v4 from git.
- Result: pending (run by Chris on the Dell).

## 2026-10-01 — v6.3 result
- Chris: "its working" after the oem_a v6.3 write (image sha 768c17e2…fc4e; read-back hash not reported in chat). The clock registers as "Smart Clock" in Spotify and plays. CLAUDE.md Findings and RESTORE.md updated.
- Open follow-ups: confirm playback quality/CPU headroom with the display running; the dealer-proxy workaround depends on the patched musl RESOLV_CONF; speaker status/log only visible via the on-screen log view; optional hygiene: rotate the Wi-Fi password (it was pasted into chat once); keep ~/work/clock-private, ~/work/librespot-cache and staged images private; consider disabling Google check-in apps; self-update path.
- Chris pasted the v6.3 read-back hash: 768c17e288ba2b8fe74deaa3bf9292fa81f248d9cc72c3fecceebaf3fe43fc4e — identical to the staged image, so the oem_a write is byte-verified.

## 2026-10-01 — Self-update (v7.0 "updater") built; mic next
- Chris chose: full self-update incl. app code; hosting in a NEW PUBLIC GitHub repo (update files only, no secrets); mic = hardware test first, later wake word + commands, possibly feeding notes/reminders/tasks to his "Alfred" git (what Alfred is and how it takes input is still to be clarified).
- Design decision: privileged install needs the app in /system/priv-app (+ /system/etc/permissions/privapp-permissions-*.xml); I believe Android 8.1 does not honour privapp-permissions from /oem, so system_a (not oem_a) gets the privileged copy; oem_a stays as is (v6.3, versionCode 9, lower than 10 → PM prefers the system copy). Unverified until a device test.
- Code: UpdateVerify.java (pure Java; tested on a desktop JVM: good signature accepted, tampered manifest/signature/garbage key rejected; an openssl-made manifest signature from make_update.sh is accepted by it), Updater.java (manifest+sig fetch, RSA-SHA256 verify, APK sha256, PackageInstaller install, rollback by health marker), MainActivity (stored config copied from the APK asset to app storage so secret-free update APKs keep it; Updater wiring; 90 s health mark; log view "check update" button), manifest permissions INSTALL_PACKAGES/DELETE_PACKAGES, versionCode 10 / 7.0-updater.
- Tools: tools/update/keygen.sh, tools/update/make_update.sh (dry-run verified in the cloud with throwaway keys), scripts/stage_system_priv.sh (tested on a synthetic ext4 image: labels copied from reference entries, fsck no new problems, APK/XML read back identical; fixed a debugfs `stat` exit-code pitfall), scripts/rebuild_clock.sh picks up ~/work/clock-private/update_url, apps/clock/UPDATES.md.
- Not verified on device: that the app becomes privileged from /system/priv-app, silent install, rollback.
- Chris: update repo is named `spotify-lonovo` (presumably github.com/chrispayneseo/spotify-lonovo); `git push` from the Dell does NOT work, so updates are uploaded by hand through the GitHub web UI (make_update.sh now prints those instructions when the output folder is not a git clone; upload the APK first and manifest.json last). From the cloud, raw.githubusercontent.com/chrispayneseo/spotify-lonovo/main/README.md returned 404 (empty repo with no main branch yet, private, or a different owner/name) — to be confirmed. His "Alfred" lives at github.com/<him>/alfred (to be read with add_repo when the mic/Alfred phase starts).
- Update signing key created on the Dell by Chris (tools/update/keygen.sh): public key sha256 09b8b8f869a9a8169410473dc2711920698fa92faf338e532e3eeef6df8de216 (private key ~/work/clock-private/update_key.pem, never committed; backup advised).

## 2026-10-01 — system_a priv-app write approved (v7.0 updater)
- rebuild_clock.sh on the Dell: config.json 859 B (includes updates.baseUrl https://raw.githubusercontent.com/chrispayneseo/spotify-lonovo/main), update_pub.der 422 B bundled, assets/librespot 8ab6a133…e27c, classes.dex 57,204 B, clock.apk sha 24c78cd5…274e (versionCode 10, 7.0-updater). (The oem_a image staged by that script, 5c66da65…7d43, is NOT going to be written.)
- scripts/stage_system_priv.sh on the Dell: source system_a.noupdate.bin 2663b1a3…753b (known good), baseline fsck clean, labels copied from BackupRestoreConfirmation / platform.xml (u:object_r:system_file:s0), fsck after: no new problems, APK and permissions XML inside the image read back identical, size unchanged (536,870,912 B). Staged image sha256 4a89378adf80845ca84675386da07cf43d24aba0ee4958ad50b357b959669324.
- Chris typed: `yes, mtk w system_a ~/work/stage_priv/system_a.priv.bin`.
- Undo: `mtk w system_a ~/work/stage_sys/system_a.noupdate.bin` (state before this change) or `mtk w system_a dumps/partitions/system_a.bin` (original stock, updates enabled again); BootROM works regardless.
- Result: pending (run by Chris on the Dell).
- system_a write result: read-back hash reported by Chris = 4a89378adf80845ca84675386da07cf43d24aba0ee4958ad50b357b959669324, identical to the staged image → system_a on the clock now carries /system/priv-app/ClockDisplay (v10) and the privapp-permissions whitelist, byte-verified. Boot result / whether the app became privileged: pending Chris's report.

## 2026-10-01 — system_a priv-app boot result and v7.0.1 (first update candidate)
- Chris's photo of the log view after the system_a write: the clock booted; header `update idle (v10)` (the /system/priv-app copy is the one running). Speaker stuck at `restarting in 48s`, four `dns: nameserver 194.168.4.100 …` lines (network DNS found), but NO librespot lines — the binary does not start. Hypothesis: the priv-app runs in the stricter `priv_app` SELinux domain which may not allow executing a file copied into app storage (it worked as a plain /oem app). The exact exception was hidden because the supervisor overwrote the status.
- v7.0.1 (versionCode 11): Speaker tries exec candidates in order — nativeLibraryDir/liblibrespot.so (always allowed for apps), the app-storage copy, /oem/app/com.chris.hello/librespot — and logs each failure plus the app's SELinux domain (/proc/self/attr/current), uid and native lib dir; build.sh also packages librespot as lib/armeabi-v7a/liblibrespot.so (verified with a dummy file: aapt shows native-code armeabi-v7a, v2 signature OK); Updater status now shows whether the install permission is granted and whether this is the updated or the system copy.
- Plan: deliver v11 through the self-update path (first real test of signed manifest → download → PackageInstaller → restart), no flash. If the install needs user confirmation (not privileged), fall back to another system_a write.

## 2026-10-01 — Self-update works: v10 → v11 over Wi-Fi, speaker running again
- Chris uploaded app-11.apk, manifest.json, manifest.sig to github.com/chrispayneseo/spotify-lonovo (manifest versionCode 11, apkSha256 013cb01a…8b38), tapped "check update" in the log view; the clock downloaded and installed it.
- Log view photo afterwards: `update idle (v11, updated-system-app, install-permission granted)` — the privileged install worked (so /system/priv-app + privapp whitelist is honoured on Android 8.1 here) and the app is now a /data update of the system app.
- Same photo: `selinux domain: u:r:priv_app:s0:c512,c768, uid 10035, nativeLibDir /data/app/com.chris.hello-<rand>/lib/arm`; `running from /data/app/…/lib/arm/liblibrespot.so`; librespot 0.8.0 started: Authenticated, `successfully put connect state`, `Launching dealer`, resolved spclient, `Using proxy`, pipe backend with S16 — the speaker is registered as a Connect device again.
- CLAUDE.md Findings and RESTORE.md updated (system_a change 7, how self-updates interact with restores).

## 2026-10-01 — Speaker confirmed; v7.1.0 microphone hardware test built
- Chris: "it works with the speakers too" — Spotify plays to "Smart Clock" through the clock's own speaker.
- v7.1.0-mic (versionCode 12), to be delivered by self-update (no flash): MicTest.java lists AudioManager input devices (type, channel counts, rates), checks RECORD_AUDIO, and if not granted calls requestPermissions (to learn whether Android can show/grant it on this device); with permission it records 2 s each from MIC 16k mono, MIC 48k stereo, VOICE_RECOGNITION 16k mono and UNPROCESSED 16k mono and reports peak/RMS in dBFS. Triggered by the log view's new "mic test" button; results appear as a `MIC:` line at the top of the log view. Manifest gains RECORD_AUDIO.
- Open questions the test answers: is there a mic path for apps, how many channels, can the permission be granted without a settings UI (else: default-permissions XML via system_a, or another route), is the hardware mic-mute switch honoured (silence).
- Alfred integration still pending: need to read github.com/chrispayneseo/alfred (repo not yet added to the session) and decide the hand-off format.

## 2026-10-01 — Mic hardware test result, Alfred read, v7.1.1
- Self-update delivered v12 (log header `update up to date (v12, updated-system-app, install-permission granted)`). `MIC:` line: 1 input device `type 15 iot_mt8167s_som ch=2, rates=48000`; MIC 16k mono 32768 samples peak -38.2 / rms -61.1 dBFS; MIC 48k stereo 192512 samples peak -37.6 / rms -63.3; VOICE_REC 16k mono peak -72.2 / rms -89.3; UNPROCESSED 16k mono peak -72.2 / rms -90.3. So the app can record (permission already usable) but levels are low (or Chris was quiet during the later takes).
- Read github.com/chrispayneseo/alfred (public; cloned read-only to /home/user/chrispayneseo/alfred, not part of this repo): Dell-first assistant, Capture → Inbox triage with approval, WhatsApp-style ingress via a Cloudflare Worker + D1 staging + Dell collector. Captured the proposed voice pipeline in apps/clock/VOICE-PLAN.md.
- v7.1.1-mic (versionCode 13): adds a "record+play" button in the log view: records 5 s from MIC 48k stereo, reports L/R peak/RMS, then plays it back through the speaker with automatic gain (peak to ≈ -3 dBFS, max +40 dB). Delivered by self-update.
- Vosk Android is on Maven Central (repo1.maven.org reachable; versions up to 0.3.75); the English model zip is not reachable from the cloud sandbox (alphacephei.com).
- v13 (record+play) self-update: after tapping "check update" the screen showed the Android boot animation (spinning Google colours) instead of the app; a power cycle brought v13 up. So after a self-update Android kills the old process but does not relaunch the HOME app by itself (v10→v11 and v11→v12 may have been luckier). v7.1.2 (versionCode 14) adds UpdateReceiver (MY_PACKAGE_REPLACED → starts MainActivity); that fix only helps from the update AFTER v14 (v14's own install may still need one power cycle).

## 2026-10-01 — Mic result 2 and v8.0.0 push-to-talk dictation built
- record+play (v13): L peak -30.2 / rms -55.5 dBFS, R peak -29.6 / rms -55.1 dBFS, playback gain +26.5 dB; Chris: "voice was clear". Both channels nearly identical. Conclusion: usable with software gain.
- The v13 self-update left the screen on the boot animation until a power cycle (see above); v14 adds UpdateReceiver (MY_PACKAGE_REPLACED → start UI), effective from the update after it.
- v8.0.0-voice (versionCode 15): Voice.java (push-to-talk: 16 kHz mono MIC, software AGC up to +40 dB, Vosk via reflection, live partial text, endpointing by Vosk, timeouts, mute detection, model loaded on demand and released after 2 min idle, model zip downloaded once from the address+SHA-256 carried by the signed manifest, unpacked to app storage), a mic button + "listening" overlay in the page (window.__voice), bridge voiceStart/voiceCancel/voiceAvailable. Updater saves manifest.voice.{modelUrl,modelSha256}. Nothing is sent anywhere yet; the text is only displayed (Alfred hand-off is the next step).
- Build: tools/vosk/fetch_vosk.sh (Vosk 0.3.75 + JNA 5.13.0 from Maven Central, SHA-256 pinned; vosk-core.jar excludes org.vosk.android.* because those classes use lambdas dx cannot convert), apps/clock/build.sh bundles libvosk.so/libjnidispatch.so as native libs and the Vosk/JNA classes into the dex when ~/work/vosk is present; update (NO_CONFIG) builds no longer carry the duplicate librespot asset (APK ≈ 8 MB); tools/vosk/prepare_model.sh downloads vosk-model-small-en-us-0.15.zip (not reachable from the cloud sandbox), writes voice.json; make_update.sh merges voice.json into the signed manifest. Cloud checks: APK contains lib/armeabi-v7a/libvosk.so + libjnidispatch.so and the dex has org.vosk.{Model,Recognizer,LibVosk} and com.sun.jna.Native; page logic tested with the fake bridge.
- Not verified on device: JNA/Vosk native loading in the priv_app domain, RAM with the model loaded next to the display and librespot, recognition accuracy, latency, behaviour while music plays.

## 2026-10-01 — v15 update refused: "install needs user confirmation"
- Chris tapped "check update" for v15; the log view's update line reads `update install needs user confirmation (app is not privileged) (v13, …` with the tail hidden behind the four buttons (only `d)` wrapped onto the next row; length analysis and a faint "NOT" suggest `install-permission NOT granted`). Per Android 8.1 PackageInstallerSession.needToAskForPermissionsLocked this prompt only occurs when the installer uid lacks INSTALL_PACKAGES → the updated app (v13, a /data update of the priv-app) appears to have lost the privilege, probably at the power cycle that followed the v13 install (v10→v11→v12 installs and headers were seen before any reboot). Not confirmed.
- Next test (cheap): power-cycle again, tap check update, read the line. Prepared v8.0.1 (versionCode 16, unpublished): update status now starts with `UPDATE [priv OK|priv MISSING, vN data-update|system-copy]`, a "privilege diag" line (INSTALL/DELETE/RECORD permissions, app flags incl. the hidden privileged flag, sourceDir, installer) in the log, and the log view is padded 46 px at the top so nothing hides under the buttons.
- If privilege really is lost after a reboot with a data update: fallback = flash a system_a whose /system/priv-app copy is the newer app (higher versionCode than the stale /data update → Android discards the update and treats the system copy as authoritative).
- Chris power-cycled again: "still asks for confirmation" → the install privilege is gone for the running /data update (v13); the self-update path is dead until the state is reset. Plan: flash a system_a whose /system/priv-app copy is v16 (versionCode 16 > data update 13 → PackageManager discards the stale update and treats the system copy as authoritative, permissions re-granted).
- Also found: the flashed system copy cannot run librespot (priv_app domain refuses app-storage exec, and a system app has no extracted lib dir) → stage_system_priv.sh now pre-extracts lib/armeabi-v7a/*.so from the APK into /system/priv-app/ClockDisplay/lib/arm/ (0755, system_file label; read-back verified on a synthetic image incl. libvosk 9 MB), and build.sh no longer ships the duplicate librespot asset (APK much smaller).
- After that flash: publish a tiny v17 update, check `UPDATE [priv OK …]` right after the install and again after a power cycle to see whether the privilege survives a reboot with a data update. If it does not, switch to a two-package design (immutable privileged loader installs the real app as a normal data app).

## 2026-10-01 — system_a v16 reset write approved
- rebuild_clock.sh on the Dell: versionCode 16 / 8.0.1-voice, config.json 859 B, index.html 40,991 B, classes.dex 282,996 B, clock.apk sha c64aa158…98e6 (8.88 MB; libs: liblibrespot.so 12,198,748 B, libvosk.so 8,985,628 B, libjnidispatch.so 122,296 B; no duplicate assets/librespot). (The oem_a image it staged, 439e1fb6…93b9, is NOT going to be written.)
- stage_system_priv.sh on the Dell: source system_a.noupdate.bin 2663b1a3…753b, baseline fsck clean, labels system_file, fsck after: no new problems, APK + 3 libs (0755) + permissions XML read back identical, size unchanged (536,870,912 B). Staged image sha256 c55be5d59e84e93c9f69b88871fc66df8c6d4794180a2df025d0e167e06c2c44 (the earlier priv image at the same path 4a89378a…9324 was overwritten, so it is no longer available as a restore point).
- Chris typed: `yes, mtk w system_a ~/work/stage_priv/system_a.priv.bin`.
- Undo: `mtk w system_a ~/work/stage_sys/system_a.noupdate.bin` (no privileged app, updates disabled) or `mtk w system_a dumps/partitions/system_a.bin` (stock, updates enabled again); BootROM works regardless.
- Result: pending (run by Chris on the Dell).

## 2026-10-01 — v16 system_a reset result, v17 prep
- After the system_a v16 write (staged sha c55be5d5…2c44) the clock shows `UPDATE [priv OK, v16 system-copy] idle`, INSTALL/DELETE/RECORD_AUDIO = yes: the privilege reset worked. (Chris's mtk read-back hash not yet reported.)
- Speaker showed `FAILED java.io.FileNotFoundException: librespot`: Speaker.prepareBinary() still required assets/librespot, which the build no longer ships (librespot is only the native lib liblibrespot.so). Fixed in v17: asset copy is optional, nativeLibraryDir candidate is used.
- Diag `privFlag=no` was a wrong-field test (hidden flag is in ApplicationInfo.privateFlags, 1<<3); v17 reads it via reflection.
- v17 (versionCode 17, 8.0.2-voice) built NO_CONFIG, apk sha 72fcf1d9…82a9 (cloud build; publish via make_update.sh on the Dell). Plan: install v17 as an update, note `UPDATE [priv …, v17 data-update]`, then power-cycle and check again to learn whether INSTALL privilege survives a reboot with a data update.
- v17 published and installed over Wi-Fi (privileged install worked: `UPDATE [priv OK, v17 data-update]`). After a power cycle: `UPDATE [priv MISSING, v17 data-update]`, INSTALL_PACKAGES=NO, DELETE_PACKAGES=NO, RECORD_AUDIO=yes, src=/data/app/com.chris.hello-…/base.apk, SELinux domain u:r:untrusted_app:s0 (not priv_app). CONFIRMED: an updated /data copy of the priv-app loses its privileged status on reboot, so a second self-update would be refused. Cause not investigated (PMS/packages.xml); design response below.
- Speaker with v17 works from the data update (librespot runs from /data/app/…/lib/arm/liblibrespot.so even as untrusted_app, authenticated, pipe sink): the speaker does not need privilege.
- Decision (proposed): two packages. Tiny immutable updater in /system/priv-app (INSTALL/DELETE_PACKAGES, never updated via PackageInstaller) installs signed updates of com.chris.hello, which moves to /system/app (non-privileged) so data updates of it never need privilege; rollback = uninstall its update back to the system copy.

## 2026-10-01 — two-package self-update built (not flashed)
- Built apps/updater (com.chris.updater v1: JobScheduler boot+6 h check, ControlReceiver CHECK/STATUS/HEALTHY/ROLLBACK guarded by signature permission com.chris.updater.CONTROL, silent install limited by setAppPackageName(com.chris.hello), 15-minute health watchdog, Cache-Control: no-cache on manifest fetches). Clock app v18 (9.0.0-updater): Updater.java is now a client; INSTALL/DELETE_PACKAGES removed from its manifest; uses the CONTROL permission.
- scripts/stage_system_two.sh (+ scripts/rebuild_two.sh wrapper) stages system_a.two.bin from the known noupdate image. Tested here only on a synthetic ext4 image (labels, readbacks, fsck OK); the real run happens on the Dell. Cloud build hashes (NO_CONFIG clock, throwaway key/url): clock 76765e5b…09e4, updater c846dd79…0ccf — not the flashable ones.
- Unverified until flashed: (a) Android reverting the v17 data copy to the v18 system copy at first boot despite the changed code path (priv-app → app); (b) uninstall-as-rollback of an updated system app from the updater; (c) the updater's boot job running as a never-launched system app. The flash needs the usual rule-4 disclosure and Chris's typed yes.

## 2026-10-04 — clock stuck on the Lenovo logo after a power-cable move (diagnosis, read-only)
- Chris powered the clock off and moved the power cable to another socket (unclean power cut); it now hangs on the logo "for ages". The two-package image (system_a.two.bin) was NOT flashed (only built and staged).
- Fastboot reachable (0bb4:0c01, serial HA12R66F): current-slot a, slot-successful:a yes, slot-successful:b yes, slot-unbootable:a no, retry-count a 0, unlocked no (same as the pre-change value; not the AVB flag). `avb-locked` read was empty/inconclusive (device dropped out mid-command).
- BootROM reads (mtk r, Dell): system_a read OK, sha256 c55be5d59e84e93c9f69b88871fc66df8c6d4794180a2df025d0e167e06c2c44 = exactly the v16 priv image written on 2026-10-01. So system_a, the bootloader and the slot state are intact; suspect userdata (unclean shutdown, fsck delay or corrupt package state; v17 data-update of the priv-app present).
- Next (read-only): mtk r userdata → e2fsck -fn. No writes until Chris types an explicit yes for the exact command.
- BootROM reads (all read-only, Dell, ~/work/now): userdata read OK; `e2fsck -fn` = structure clean (passes 1-4 OK), only free block/inode counter differences (expected with -n, journal not replayed) → userdata filesystem is NOT corrupted.
- boot_a d86df603…, tee_a e1ab9f20…, vendor_a 3fb1e224…, para 0088a118…, metadata 83ee4724… all identical to the original dumps. vbmeta_a = 7446f280… (the patched value, as expected). system_a = c55be5d5… (v16 image).
- misc differs from the original dump only at bytes 2056/2060 (A/B slot priorities, a now higher: our `set_active a`) and the trailing CRC at 2076-2079; command/status/recovery fields are all zero → harmless.
- A shell mistake of mine cost one read: `~` after a comma in `mtk r a,b file1,file2` is not expanded, so mtkclient's writer thread died and the read stalled; use absolute paths. Nothing was written to the clock.
- Still unchecked: oem_a (expected 768c17e2…). Boot path is otherwise intact; remaining suspects are state inside userdata (v17 data-update, package/settings databases) or oem_a.
- userdata copy inspected (mounted read-only on the Dell): clean ext4; system/dropbox holds 1179 SYSTEM_TOMBSTONE + 499 system_server_wtf markers (all `.lost`, empty); the tombstones are all com.google.android.apps.mediashell (/oem/app) aborting in Chromium jni_android.cc. Crash bursts: Oct 1 19-21h and Oct 3 12-16h; last write on the partition Oct 3 15:38, i.e. the boots since then write nothing to /data (hang before userspace).
- packages.xml: com.chris.hello is a /data update (v17, isOrphaned=true) of a system package recorded at /oem/app/com.chris.hello (version 9, the old oem_a copy, NOT privileged) — this, not a random loss, explains why INSTALL_PACKAGES disappears after a reboot. Lesson: oem_a must not carry a second copy of the app; restore oem_a to stock when the two-package design is flashed.
- Disclosure given and approved by Chris, verbatim: "yes, mtk w userdata dumps/partitions/userdata.bin." (restore userdata from the Phase 2 dump; undo = mtk w userdata ~/work/now/userdata.bin, today's state). Pre-check: dumps.sha256 vs the dump's hash (Chris to confirm); read-back verification to follow. Executed by Chris on the Dell, not by Claude.
- RESULT (2026-10-04): `mtk w userdata dumps/partitions/userdata.bin` completed (wrote to sector 4787496, count 10482359, same as the original read; hash pre-check: dumps.sha256 userdata 49b1cad1…0d84 = the file, `sha256sum -c` clean). Executed by Chris on the Dell with the sleep inhibitor. Read-back not done. First normal boot afterwards: the clock boots to the clock screen again. Conclusion: the failure lived in userdata state; all flash partitions were intact. Root cause not proven. Strong suspect: duplicate copies of com.chris.hello (/system/priv-app v16 and /oem/app v9 from oem_a) confused PMS (packages.xml had codePath=/oem/app with nativeLibraryPath=/system/priv-app/…, isOrphaned=true) and mediashell crash-looped around the app replacements; unproven.
- State now: system_a v16 priv image, oem_a v6.3 (still carries the second copy of the app), vbmeta_a patched, slot a, userdata = Phase 2 original (so no v17 update, no voice model, no saved settings).

## 2026-10-06 — second hang after the userdata restore; slot b test
- After the restore the clock booted once to the clock screen, then hung again after an unplug/replug. Power ruled out (same with and without the A-to-A cable to the Dell). Boot shows the animated Lenovo logo (Android boot animation) then a static logo; no touch response; no new device in the router's Connected Devices list while it sits there.
- Offline analysis of the failed-state userdata copy: only com.chris.hello is updated in /data (no Google package updates), so the "Google app auto-update" hypothesis is refuted. `isOrphaned="true"` also appears on stock OEM packages (mediashell), so it is not specific to our app (an earlier remark of mine implying otherwise was wrong). mediashell (stock /oem/app, version 2608151) crash-loops (SIGTRAP in Chromium jni_android.cc) in bursts (Oct 1 19-21h, Oct 3 12-16h); 499 system_server_wtf markers; all dropbox entries are empty `.lost` files. userdata read/write ran at ~1.0-1.6 MB/s versus ~3.4-3.9 MB/s for other partitions (possible slow flash region; unproven).
- Disclosure given and approved by Chris, verbatim: "yes, fastboot set_active b". Changes only the active-slot flag in misc (A/B metadata); undo `fastboot set_active a`; backups ~/work/now/misc.bin (current) and dumps/partitions/misc.bin (original, b active). Purpose: boot the stock slot b to tell slot-a-specific faults from shared state/hardware. Executed by Chris on the Dell, not by Claude.
- 2026-10-06 diagnosis summary: (1) after the failed boots userdata is 98% full (97 MB free of 5.3 GB) because com.google.android.apps.mediashell/app_cast_shell/Crashpad/pending holds ~19,000 crash dumps (4.7 GB); original dump had 4.8 GB free. (2) mediashell (stock /oem app) aborts every ~2 s (SIGTRAP, Chromium jni_android.cc "Please include Java exception stack"); the exception text is not recoverable because dropbox entries are empty (`.lost`, no space to save). (3) The crash loop started while the clock was running (first records Oct 3 12:58, ~2 h before the power move at ~15:06), so unplugging is probably not the trigger. (4) cast_shell.log is dated 2020-04-24 (factory) so its forced-update lines are NOT evidence of an update on our boots (an earlier remark of mine implying so was wrong); the mechanism (force update when the network first connects, via update_engine, which we disabled) is still a candidate but unproven. (5) Slot b hung identically with the same userdata; Wi-Fi off also hung (state was already disk-full, so inconclusive). (6) Slot state: both slots successful, none unbootable, retry 0 (no sign of an installed OTA).
- Disclosures given and approved by Chris, verbatim: "yes, fastboot set_active a" (undo of the slot-b test; undo `fastboot set_active b`) and "yes, mtk w userdata ~/lenovo-spotify/dumps/partitions/userdata.bin" (restore the Phase 2 original, sha 49b1cad1…0d84; undo `mtk w userdata ~/work/now/userdata.fail2.bin`, the failing state kept on the Dell). Plan: run normally; if it gets stuck again, pull the power at once and read userdata while there is free space to capture real crash records. Executed by Chris on the Dell, not by Claude.
- RESULT (2026-10-06 evening): `fastboot set_active a` OKAY (current-slot a); `mtk w userdata dumps/partitions/userdata.bin` completed (998 KB/s, sector 4787496 count 10482359, same as the original read). Boot: back to the clock (a Home chooser appeared, Clock Display + Always selected). Controlled power-cycle test (Option 1): last touched 13:33; unplug/replug 13:51 -> Home chooser again (the "Always" choice from the previous boot had not been saved, probably pulled too soon), selected, clock OK; unplug/replug 13:57 -> booted straight to the clock. Two clean power cycles on a clean disk. Conclusion so far: a plain unplug does not trigger the hang; the mediashell crash loop seems to start while running (first records Oct 3 12:58 vs power move ~15:06). Cause still unknown.
- Plan: soak test (no changes: no update, no flashing) for 24-48 h; if stuck again, pull the power at once, note the time, read userdata (mtk r userdata ~/work/now/userdata.fail3.bin ~25 min), replay journal on a copy, inspect dropbox/tombstones/Crashpad while space is free so the Java exception is recoverable. Then change one thing at a time (v17 speaker fix first). Voice/Alfred work and the two-package design are paused until the clock is stable.

## 2026-10-06 — maintenance image prepared (staging only, nothing written to the clock)
- Goal (Chris): stop needing the USB cable to the Dell. Plan in MAINTENANCE.md.
- scripts/stage_system_two.sh now optionally adds ADB over Wi-Fi (`/adb_keys` from ~/.android/adbkey.pub with label adb_keys_file, `/system/etc/init/clock-adb.rc`: service.adb.tcp.port=5555 + restart adbd after boot). Tested on a synthetic ext4 image (labels, readbacks, fsck). New scripts/stage_oem_trim.sh stages oem_a from the stock dump with optional REMOVE_PKGS (recursive debugfs removal; found and fixed two bugs in testing: leading-zero modes, silent debugfs errors). scripts/rebuild_two.sh checks for the ADB key.
- Unverified until flashed: adbd on this build honours service.adb.tcp.port and can read /adb_keys under SELinux; Android's handling of the system copy (v18 > data v17) with the changed code path; uninstall-as-rollback by the updater. Decisions pending: REMOVE_PKGS (mediashell) after the 17:30 snapshot read.

## 2026-10-06 evening — snapshot read result (userdata.snap1, taken ~18:35 after the 13:51 restore)
- Read OK. The mediashell crash loop is running continuously in the background while the clock looks normal: dropbox 1084 SYSTEM_TOMBSTONE records (now real .txt.gz files, ~14 KB, newest 18:33), Crashpad/pending = 633 MB, 16,120 files (~8,060 dumps). 8,060 dumps x ~2.1 s = 4.7 h = the uptime since ~13:51, so mediashell has crashed every ~2 s since the first boot after the restore (not triggered by music or the app update). Disk fill rate ~135 MB/h; free ~4.4 GB; full in ~30 h.
- The tombstone texts contain only the native abort (SIGTRAP, jni_android.cc "Please include Java exception stack"), no log section: the Java exception is not recoverable from /data; needs adb logcat. Oldest dumps show 2022-12-16 (the clock's wrong date before network time).
- Unexplained: no crash records at all between Oct 1 ~21:00 and Oct 3 12:58 (about 40 h of normal running on the same app version).
- Decision proposed to Chris: maintenance image = system_a.two (clock v18 /system/app + priv updater + ADB over Wi-Fi), oem_a from stock with REMOVE_PKGS=com.google.android.apps.mediashell, userdata clean restore. Chris created ~/.android/adbkey(.pub) on the Dell. Next: Chris runs `bash scripts/rebuild_two.sh` and `REMOVE_PKGS=com.google.android.apps.mediashell bash scripts/stage_oem_trim.sh` (staging only); then rule-4 disclosures and typed yes per write.

## 2026-10-06 night — maintenance images staged on the Dell (nothing written to the clock)
- `bash scripts/rebuild_two.sh` on the Dell: ADB key found; clock APK (v18 9.0.0-updater, config baked in, secrets: never share) sha 2ec77804…ab30; updater v1 sha 26fa6986…830a; staged ~/work/stage_two/system_a.two.bin sha256 b691f10f03d88d50a8abfbc67993429bd1d801a271b755533760c0dc2d95f4a0 (source = known noupdate image, size unchanged 536870912; labels, readbacks and libs verified, includes /adb_keys + clock-adb.rc).
- `REMOVE_PKGS=com.google.android.apps.mediashell bash scripts/stage_oem_trim.sh` aborted itself: after the removal fsck reported 2 blocks (55302-55303) marked used in the bitmap but unused (a harmless leak, e2fsck exit 4). oem_a on the Dell has 5 packages: mediashell, talkback, sparrow.oem, assistant.core, assistant.launcher. Fix pushed: the script now repairs ONLY bitmap/count differences on the staged copy (refuses anything else), re-runs fsck to exit 0, and checks that every other file in the image is identical to the source (path, mode, size). Tested on synthetic images (repair path exercised with a stubbed e2fsck). Chris to `git pull` and rerun it.
- Pre-flight (Chris, Dell): sha256 oem_a.trim.bin 330559913f3c…2f1d, system_a.two.bin b691f10f03d8…f4a0, userdata dump 49b1cad1dd86…0d84 (matches dumps.sha256); undo backups present: ~/work/now/oem_a.bin (sha 768c17e2…, v6.3), ~/work/now/system_a.bin (c55be5d5…, v16), ~/work/now/userdata.snap1.bin (read 2026-10-06 ~18:35).
- Disclosure given and approved by Chris, verbatim: "yes, mtk w oem_a,system_a,userdata /home/chris/work/stage_oem/oem_a.trim.bin,/home/chris/work/stage_two/system_a.two.bin,/home/chris/lenovo-spotify/dumps/partitions/userdata.bin". Changes: oem_a = stock minus mediashell (also drops the old second copy of our app); system_a = two-package image (clock app v18 in /system/app, privileged updater, ADB over Wi-Fi: /adb_keys + clock-adb.rc); userdata = Phase 2 original (clears 646 MB of crash dumps and the v17 update). Undo: mtk w oem_a ~/work/now/oem_a.bin; mtk w system_a ~/work/now/system_a.bin; mtk w userdata ~/work/now/userdata.snap1.bin. No protected partition touched. Executed by Chris on the Dell (BootROM), not by Claude.
- RESULT (2026-10-07, Chris, Dell): maintenance write completed, no errors: oem_a.trim.bin -> sector 2739496 count 1024000 (6.27 MB/s); system_a.two.bin -> sector 265256 count 1048576 (6.32 MB/s); userdata.bin -> sector 4787496 count 10482359 (1.06 MB/s). Read-back of oem_a/system_a offered next (expected 33055991…, b691f10f…); first boot, log-view header (expect `UPDATE [updater OK, v18 system-copy]`) and `adb connect <ip>:5555` to follow.

## 2026-10-07 — first boot of the maintenance image (Chris, photo of the log view)
- Boots to the clock; header `UPDATE [updater NOT HEARD, v18 system-copy] waiting for the updater`. librespot authenticated as the account and running from /system/app/ClockDisplay/lib/arm/liblibrespot.so (system-app native libs work; earlier proxy errors are start-up retries). `nmap -p 5555 --open -Pn 192.168.0.0/24` found nothing: no ADB on the network.
- Hypothesis for NOT HEARD (unconfirmed, ~80%): com.chris.updater DEFINES the signature permission com.chris.updater.CONTROL but did not request it with <uses-permission>; a defining package does not hold its own permission automatically, so its status broadcasts to the clock (registered with broadcastPermission=CONTROL) are dropped. The clock->updater direction (CHECK/HEALTHY/ROLLBACK) should still work, so the updater may be functioning. Fix is in apps/updater/AndroidManifest.xml (needs the next system_a image; the updater is never updated by design).
- ADB-over-Wi-Fi cause unknown. v19 (9.0.1-diag, NO_CONFIG cloud build sha 35e8a297…afc7) adds `sysdiag` lines to the log view: updater package (installed, privileged, holds CONTROL/INSTALL/DELETE), clock holds CONTROL, ADB properties (service.adb.tcp.port, init.svc.adbd, persist.sys.usb.config, ro.adb.secure, ...), clock-adb.rc and /adb_keys present/readable, and a socket probe of 127.0.0.1:5555. Publishing v19 via make_update.sh is also the first end-to-end test of the updater's install path (the clock cannot report status, but the header version should change to v19 data-update).

## 2026-10-07 — v19 installed by the updater, then rolled back; root cause found
- v19 (diag) was published; after a reboot the updater installed it silently (header: `updater installed, silent, v19 data update`): the two-package install path WORKS end to end. Next morning the clock was back on v18 system-copy.
- Cause (explained by the code, not yet seen on screen): `sendBroadcast(intent, permission)` delivers only to receivers that HOLD the permission. com.chris.updater defines com.chris.updater.CONTROL but did not request it, so it does not hold it. Therefore (a) the clock's CHECK request (the "check update" button) never reached the updater, (b) the clock's HEALTHY confirmation never reached it, (c) the updater's replies to the clock (registered with broadcastPermission=CONTROL, sender must hold it) were dropped. With no HEALTHY ack, the updater's watchdog (installed version not reported healthy within 15 minutes) rolled v19 back at its next check (the boot job after the power cycle) and blocked v19 (blocked_vc=19; a higher version is still allowed). The rollback path (uninstall of an update of a system app by the updater) therefore works too.
- Fix without reflashing: v20 (9.0.2-msgfix) in the clock app only: no receiverPermission on the clock's sends, no broadcastPermission on its status receiver; protection stays with the updater's manifest (ControlReceiver requires CONTROL from the sender, which the clock holds if the signature permission was granted: shown by the v19/v20 `sysdiag` line). Status hints are only trusted for URLs under https://github.com/chrispayneseo/spotify-lonovo/ with a 64-hex SHA. The updater manifest fix (uses-permission CONTROL) stays in the source for the next system image. v20 NO_CONFIG cloud build sha fb34a1e8…53b5 (the Dell build differs).
- Risk: if the clock app does not hold CONTROL, its CHECK/HEALTHY still will not reach the updater and v20 will be rolled back too (at the next check >= 15 min after install; boot job or every 6 h). Read the `sysdiag` lines promptly after v20 installs.

## 2026-10-07 — v20 result and v21 (ADB relay)
- v20 installed by the updater (header `UPDATE [updater OK, v20 data-update] installed (v20)`): the CHECK/HEALTHY/status messages now work. sysdiag (photo): updater v1 /system/priv-app/ClockUpdater privileged=yes holdsCONTROL=NO holdsINSTALL=yes holdsDELETE=yes | clock holdsCONTROL=yes (confirms the missing uses-permission bug); clock-adb.rc exists, /adb_keys exists (not readable by the app: expected), adb props: s.adb.tcp.port=5555 init.svc.adbd=running usb config adb ro.adb.secure=1 ro.debuggable=0 boot_completed=1; something ANSWERS on 127.0.0.1:5555. `update diag: RECORD_AUDIO=NO` (the clock app is now a normal app and must ask for the microphone).
- From the Dell: `nmap -p 5555` on the clock = closed, so adbd answers on loopback but not over Wi-Fi. The clock is 192.168.0.175 (found with `avahi-browse -rt _spotify-connect._tcp`: librespot's device-id hostname 4357d1d5eb14e624.local; the Android-2.local entry at .121 is another device).
- v21 (9.0.3-adbrelay): AdbRelay.java forwards port 5556 (peers on the clock's /24 only, max 4 connections) to adbd on 127.0.0.1:5555 so `adb connect 192.168.0.175:5556` can work (adbd still needs the key in /adb_keys: if `unauthorized`, that is the cause); sysdiag also probes the clock's own Wi-Fi address on 5555 (loopback-only bind or firewall?) and shows relay status; the mic button now requests RECORD_AUDIO when it is missing. Relay logic tested on a desktop JVM against a fake adbd (3 connections relayed). v21 NO_CONFIG cloud build sha b4e6c589…7b (Dell build differs).
- RESULT (2026-10-07 09:08): ADB over Wi-Fi WORKS. The clock's Wi-Fi address is 192.168.0.15 (from the v21 `sysdiag net:` line; earlier I wrongly took 192.168.0.175, a different librespot device, for the clock). nmap: 5555 and 5556 both open; `adb connect 192.168.0.15:5555` and `:5556` both connected and `adb devices` lists both as `device` (key accepted: /adb_keys, its label and clock-adb.rc are fine). The 5556 relay is therefore redundant (remove in a later update). Header: `UPDATE [updater OK, v21 data-update] up to date (v21)`; `MIC: permission dialog result: GRANTED`. Next: adb checks (pm list, df /data, crash log) to confirm the mediashell crash loop is gone.
- adb checks (2026-10-07 09:15, clock up 24 min): Android 8.1.0; packages: com.chris.hello, com.chris.updater, com.google.assistant.core, com.google.assistant.launcher (mediashell gone); /data 4.8G size, 164M used, 4.6G free (4%); `logcat -b crash` empty; error log shows only `CastManagerHelper: CastManager initialization failed, retry / Cast APK was not found` every 5 s from com.google.assistant.core (pid 747, 0.3% CPU: harmless). Load average 5.0 but CPU use ~6% in total (clock app 1.5%, system_server 1.3%, webview 1.2%, surfaceflinger 1.1%): kernel threads, not a problem. Conclusion: crash loop gone, disk stable, updater and ADB working. Documented in OPERATIONS.md, CLAUDE.md Findings and RESTORE.md.

## 2026-10-07 morning — after the power cycle: Google setup page, adbd not listening
- After a power cycle the clock shows the Home chooser (Always then sticks: next boot goes straight to the clock) and a few seconds later a Google setup page ("get the Google Home app to begin set up") takes the screen. adb earlier (09:08-09:15, boot with uptime 24 min) worked: Android 8.1.0, packages com.chris.hello/com.chris.updater/com.google.assistant.core/launcher (mediashell gone), /data 4.6G free (4%), crash log empty, only `CastManagerHelper: CastManager initialization failed, retry / Cast APK was not found` every 5 s from com.google.assistant.core (pid 747, 0.3% CPU); load average 5.0 but ~6% CPU total. On the following boots port 5555 is CLOSED (nmap) while 5556 (our relay) is open and the relay's adbd side is dead (adb shows the 5556 device `offline`): adbd is not listening on this boot. Unknown cause; hypothesis: a race between our one-shot `sys.boot_completed` rc and whatever (ThingsAdbEnabler / setup flow) resets adbd or its tcp port.
- Clock IP confirmed 192.168.0.15 (MAC 84:B8:B8:34:7F:FB, via `ip neigh` after an nmap sweep).
- v22 (9.0.4-diagserver): DiagServer.java serves a read-only text page on port 5557 (peers on the /24 only): versions, updater status, sysdiag lines, HOME candidates and the resolved HOME, a timeline of changes to adb-related system properties (sampled every 5 s) plus clock-window focus gained/lost and activity onStart/onStop, and the speaker log. `curl http://192.168.0.15:5557/` works without adb or the screen. Purpose: find out what changes adbd and what takes the screen. NO_CONFIG cloud build sha 0a395f17…4aae. Fallback plan if needed: one BootROM session writing oem_a without com.google.assistant.core/launcher and system_a with a sturdier adb rc + the updater's uses-permission fix (no userdata write).
- 2026-10-07 ~09:50: v22 (status page) did not install after a power cycle (port 5557 closed, relay 5556 open: still v21) and adbd is still not listening (5555 closed); the Google setup page covers the clock screen, so the on-screen log is unreachable. Decision (Chris agreed): remove the Assistant packages from oem_a, one change at a time. Staged: `STAGE=$HOME/work/stage_oem2 REMOVE_PKGS="com.google.android.apps.mediashell com.google.assistant.core com.google.assistant.launcher" bash scripts/stage_oem_trim.sh` on the Dell -> ~/work/stage_oem2/oem_a.trim.bin sha256 fe646008a62bec8640ba6e12b3f2024a2a4709efcfb98d365883fbf9461b7afd (packages left: talkback, sparrow.oem; the other 65 entries identical to the stock dump; a bitmap-only fsck repair applied on the staged copy).
- Disclosure given, and approved by Chris as "yes mtk w oem_a /home/chris/work/stage_oem2/oem_a.trim.bin" (his first message was the bare command without "yes" and was not accepted): changes only oem_a (removes com.google.assistant.core and com.google.assistant.launcher; mediashell stays removed); system_a, userdata and protected partitions untouched; ~10 min; undo `mtk w oem_a /home/chris/work/stage_oem/oem_a.trim.bin` (the image currently on the clock, sha 33055991…) or the stock dump dumps/partitions/oem_a.bin. Executed by Chris on the Dell, not by Claude.
- 2026-10-07 ~10:20: oem_a without mediashell/assistant.core/assistant.launcher written and verified by read-back (sha fe646008…7afd); after boot the clock still shows the clock face and a few seconds later a Google setup page ("get the Google Home app to begin set up"), so that page comes from a package that is not in oem_a (system_a has the rest). Added tools/find_in_image.py (read-only: dumps every APK under given folders of an ext4 image with debugfs and searches resources/manifest/dex for a text, UTF-8 and UTF-16) to find which app owns the page without touching the clock; tested on a synthetic image.

## 2026-10-07 midday — the Google setup page was slot B (stock), not a missing package
- Evidence chain: usagestats (userdata.snap2 at 11:15, snap3 at 12:27, read-only mounts of copies) show on every boot FallbackHome -> com.chris.hello.MainActivity (~2.4 s) -> MainActivity paused ~16 s -> com.google.android.apps.mediashell CastWebContentsActivity resumed 27-41 ms later. The flashed oem_a verified by read-back as stage_oem2 (fe646008…7afd: no mediashell/assistant.core/assistant.launcher), find_in_image found no mediashell in system_a, oem_a or vendor_a, yet mediashell's data dir was written 10:20-10:48. device_provisioned=1 and user_setup_complete=1 (set by iotsetupwizard), so not a provisioning flag. packages.xml still lists mediashell (codePath /oem/app/..., isOrphaned) as a leftover record.
- `fastboot getvar all` (read-only, 2026-10-07 ~12:45): current-slot b; slot-successful a=no b=yes; slot-retry-count a=0 b=0; slot-unbootable a=yes b=no. So the bootloader marked slot A unbootable (retries exhausted) and the clock has been booting STOCK slot B: oem_b still has mediashell and the Cast setup page, system_b has no clock-adb.rc / ADB keys (hence port 5555 refused), and our app only runs because its update lives in /data/app. Our oem_a/system_a writes had no effect on those boots.
- Likely cause: after `set_active a` the slot is "not successful" with a countdown of retries; nothing marks it successful because update_engine was disabled (we blocked it from running), so after a few boots the bootloader falls back to slot B. This also fits the "stuck on logo" days and the version going back to v18.
- No writes made in this step. Proposed fix (needs disclosure + typed yes): `fastboot set_active a` (undo `fastboot set_active b`) and a way to mark slot A successful on every boot (check system_a for bootctl/update_verifier first).

## 2026-10-07 afternoon — slot-success rule staged and written to system_a
- scripts/stage_slot_mark.sh (tested on a synthetic image; no device access) adds ONE file to the system_a image that is on the clock (b691f10f…f4a0): /system/etc/init/clock-slot.rc. On sys.boot_completed it starts update_engine (stock Android's update_engine marks the boot successful ~45 s after start; update_engine.rc itself stays `disabled`) and a helper service `clock_ue_timer` (`sh -c "sleep 150"`, seclabel u:r:shell:s0, as in init.rc's console service) whose exit stops update_engine again. Staged on the Dell: ~/work/stage_slot/system_a.slot.bin sha256 5850a50f9617f2fbc8857e596a98b796ae78af85b3e5e08d9d7b29403bd2fadf (fsck: no new problems; label u:object_r:system_file:s0; mode 0644; rest of /system/etc/init identical; size unchanged). Untested assumptions: that update_engine alone marks the slot successful here, and that the timer service starts in that SELinux domain.
- Disclosure given for `mtk w system_a /home/chris/work/stage_slot/system_a.slot.bin` (only system_a changes; clock was booting slot B so system_a was not in use; undo = `mtk w system_a /home/chris/work/stage_two/system_a.two.bin`, stock = dumps/partitions/system_a.bin). Executed by Chris on the Dell; read-back sha256 of system_a = 5850a50f…2fadf (verified). Chris's typed "yes mtk w system_a /home/chris/work/stage_slot/system_a.slot.bin" reached the session AFTER the read-back result, so the order of approval and write is not provable from the session; recorded here as it happened.
- Next: write 2 = `fastboot set_active a` (slot metadata only; undo `fastboot set_active b`), needs its own typed yes; then boot, wait 3 min, read-only `fastboot getvar all` to check slot-successful:a.
- Write 2 done by Chris after his typed "yes fastboot set_active a": `Setting current slot to 'a' OKAY`. Boot on slot A: clock face shown (Chris). After 3 min powered, read-only `fastboot getvar all`: current-slot a; slot-successful a=yes b=yes. So clock-slot.rc works: update_engine marks slot A successful and the bootloader no longer counts it down. Still to confirm: no Google setup page on this boot (it came from stock slot B), adb on :5555 works, and the state survives several power cycles.
- Survival check (2026-10-07, after Chris power-cycled the clock several times): `fastboot getvar`: current-slot a; slot-successful a=yes b=yes; slot-retry-count a=0 b=0. adb: slot_suffix _a; uptime 86 s: clock_ue_timer and update_engine running; uptime 171 s: both stopped; resumed activity com.chris.hello/.MainActivity; packages: only com.chris.updater and com.chris.hello (no mediashell/assistant). Slot A is stable; the Google setup page is gone. Documented in OPERATIONS.md, CLAUDE.md Findings and RESTORE.md (item 10).

## 2026-10-07 — weather (v23) built, not yet published
- Chris chose option B (strip on the clock page) and D (weather page on the last dot) from the mock-ups, units °C, location from a UK postcode (kept out of the repo; to be set by adb broadcast, see OPERATIONS.md "Weather").
- Code: apps/clock/src/com/chris/hello/Weather.java (Open-Meteo fetch, cache file weather.json, 15 min refresh, pure `parse`), WeatherReceiver.java (DUMP-protected location setter), MainActivity (start + `Android.weather()` + a WEATHER line in the log view), manifest versionCode 23 / 9.1.0-weather; apps/clock-ui/index.html (track 3200 px, 4 dots, #wx strip, page 3, icon sprite, mock data, `?page=weather`, `?wx=none`); preview.py + 8 weather PNGs in apps/clock-ui/preview/.
- Checked here (no device): NO_CONFIG build succeeds (aapt badging: versionCode 23, receiver with DUMP permission); `Weather.parse` desktop test (apps/clock/tests/WeatherParseTest.java, org.json from Maven) passes 10 checks (fields, rain-at, wind, null rain chance, already-raining, midnight rollover, labels, url, bad body). NOT tested: the live Open-Meteo call (this sandbox's proxy returns 403 for open-meteo.com) and the on-clock rendering of the new page.
- 2026-10-07 evening: Chris reports the weather is live on the clock (v23 installed through the updater, location set by the adb broadcast, strip on the clock page and the weather page on the last dot both working). The live Open-Meteo call, untested in the sandbox, therefore works on the device. v22 was skipped (v23 > v22).

## 2026-10-07 evening — loose ends
- Clock app v24 (9.1.1-tidy): AdbRelay removed (port 5556 relay was redundant once 5555 worked); its two LAN helpers (allowedPeer, localIpv4) moved to Net.java for DiagServer and the sysdiag line; the `relay:` part of the net line is gone. NO_CONFIG build ok (versionCode 24, sha 2f53ef72…ba06 for the sandbox build; the Dell build differs). To publish: `bash tools/update/make_update.sh "tidy"` on the Dell.
- Updater v2 (versionCode 2, 1.1): same code, manifest already requested com.chris.updater.CONTROL after the v1 build. New scripts/stage_updater_fix.sh replaces only /system/priv-app/ClockUpdater/ClockUpdater.apk in the system_a image that is on the clock (source ~/work/stage_slot/system_a.slot.bin, 5850a50f…), keeping owner, mode and SELinux label, and checks fsck, label, read-back of the APK, that clock-slot.rc and the clock APK are unchanged and that the image size is unchanged. Tested on a synthetic image (found and fixed a pipefail/SIGPIPE trap in my own `unzip | grep -q` check). Nothing written to the clock; the real write (`mtk w system_a …`) needs a disclosure and Chris's typed yes.
- Not done yet: Wi-Fi password rotation (needs a safe way to hand the clock the new credentials first; see the question to Chris), key backup (Chris), stability watch (wait a few days, then `fastboot getvar`).
- Disclosure given for `mtk w system_a /home/chris/work/stage_updfix/system_a.updfix.bin` (only system_a changes: ClockUpdater.apk v1 -> v2, rest verified identical; undo `mtk w system_a /home/chris/work/stage_slot/system_a.slot.bin` 5850a50f…; stock dumps/partitions/system_a.bin). Chris's first message was the bare command and was not accepted; his typed "yes mtk w system_a /home/chris/work/stage_updfix/system_a.updfix.bin" followed. Executed by Chris on the Dell. Read-back sha256 of system_a = a153a99aebb2e3353def379837fa1f3169d26b4d43657cde46bf4c0c6be6ca13 (matches the staged image). Staged image build: updater.apk ec352b0e…8ec (v2, Dell build with the real update URL and public key). Next: boot, wait 3 min, `adb shell dumpsys package com.chris.updater` (expect versionCode 2 and CONTROL granted), slot check (expect current-slot a, slot-successful a yes).

## 2026-10-07 evening — v24 rolled back after the updater-v2 flash
- After the system_a write (updater v2) the clock came up with 3 dots (clock app v18, system copy). `dumpsys package com.chris.hello`: codePath /system/app/ClockDisplay, versionCode 18. `logcat -d -s ClockUpdater`: `13:54:56 rolling back: v24 never reported healthy` then `installed (v18)`, `package replaced: starting the UI`. So Chris had published v24, the updater installed it, and the 20+ minute flash session (clock off) used up the updater's 15-minute wall-clock health window; at the first boot check it rolled back (removing the whole update, so v23 and the weather went with it) and blocked v24 (blocked_vc=24).
- Not a bug in v24 as far as known (it never ran for 90 s). Recovery without a flash: same code as v25 (versionCode 25, 9.1.2-tidy); updater installs any version above the blocked one. The watchdog flaw (wall time incl. powered-off time; one-shot check) is documented in OPERATIONS.md; proper fix = updater v3 (needs a system_a write, bundle with the next flash). The weather location (SharedPreferences) may or may not have survived the rollback; if the strip stays empty after v25, re-send the adb broadcast.
- 2026-10-07 late: v25 published (manifest/apk/sig verified identical locally and on GitHub; apk sha aeb0c068…dada9) and installed by the updater after "check update" (the earlier "v24 is blocked" header was GitHub's raw cache lagging). The first screen said "no weather yet": the saved location was lost with the rolled-back update's app data; re-sent with the adb broadcast (Romsey, 2-decimal coordinates) and the weather is back on the clock (strip + page). Lesson: after any rollback or app-data reset, re-send the weather location. Updater v2 is running (`update diag: updater=2`, header `updater OK`).
- Still open: confirm `dumpsys package com.chris.updater` shows CONTROL granted; slot check after a few days; key backup (Chris); Wi-Fi password rotation design (waiting on Chris's decision); updater v3 (boot-count watchdog) to bundle with the next flash.

## 2026-10-07 evening — step 1 built: lyrics only while playing, and Up next (v26)
- Built for the plan agreed with Chris (scope pages in docs/): the lyrics page exists only while a song plays and for 1 minute after a pause (nothing loaded: gone at once; dots 4 or 3; swiping skips it; if you are on it when it goes you land on Now playing); the up-next box (option B: next cover, name, artist, countdown line, see-through, last 10 s); a queue button next to the device button (hidden when the queue is empty) opening a scrollable sheet (option C). apps/clock-ui/index.html (pages now have logical ids and slots, dynamic dots, #upnext, #qbtn, #qsheet, window.__queue), Spotify.queue()/parseQueue(), MainActivity.fetchQueue() (at song start, ~15 s before the end, and from Android.refreshQueue()); manifest 26 / 9.2.0-upnext; preview.py shots (upnext-box-day/night, upnext-sheet, upnext-empty, lyrics-hidden) and refreshed now/art/lyrics PNGs.
- Checks run here (no device, no Spotify access): apps/clock-ui/tests/test_pages.py, 22 checks with a fake clock and bridge (lyrics gone after 61 s paused and back on play, 30 s grace kept, box at 9 s left and not at 10.5 s, countdown line, stale queue ignored, queue forgotten on a new song, sheet opens/closes and asks for a fresh queue, swiping skips the hidden page, moves to Now playing when the music stops, no page errors); apps/clock/tests/SpotifyQueueTest.java, 8 checks (null entries, artists joined, 64 px picture, podcast episode, no pictures, cap 30, empty); NO_CONFIG build ok (sha d642c01e…c1d4 for the sandbox build; the Dell build differs).
- Known differences from the mock-ups: Spotify's queue response does not say whether a song came from the user's queue or a playlist, so the sheet shows the album name on the right instead of "Your queue / From playlist". The backdrop blur on the box is in (`backdrop-filter`, two CSS lines to remove) but its cost on the clock's graphics is unmeasured. The queue request itself is untested against the real service (the sandbox proxy blocks Spotify).
- Next: publish with `bash tools/update/make_update.sh "lyrics rule and up next"` on the Dell (upload app-26.apk, manifest.sig, manifest.json last), leave the clock powered 5+ minutes, then test on the clock; weather location may need re-sending only after a rollback.

## 2026-10-07 night — step 2 built: weather page, 7-day strip, rain alert (v27)
- Chris confirmed step 1 (v26) works on the clock ("works perfect"). Step 2 as agreed in the scope page: the weather page now shows now/feels-like/wind on the left, the next 12 hours on the right (rain-chance bars + temperature line) with sunrise and sunset, and a 7-day strip along the bottom (the 5-day list is gone). Rain alert on the clock page = option B: small cloud top right with drops falling from its base down to the top of the flip tiles (the box ends at exactly y = 92, checked), "Rain in 25 minutes / Heavy at 4 pm · 90%" (or "Raining now / Easing around 3 am") top left.
- Weather.java: request now asks for 8 days, hourly temperature, rain chance and amount, 15-minute rain (`minutely_15=precipitation&forecast_minutely_15=24`), sunrise and sunset; `parse` adds `hours` (next 12 whole hours), `sun` and `rain` {state none|soon|now, startMin, word, peakAt, peakP, endsAt}; rain timing uses the 15-minute series or, if missing, one built from the hourly amounts; alert only for a wet quarter-hour within 60 minutes whose hour has a chance of 50% or more, or when it is raining now (weather code or 15-minute data); Heavy >= 2.5 mm/h, Moderate >= 0.5, else Light; refresh every 5 minutes while rain is near. Page counts the minutes down between fetches and drops the alert when the forecast is 30+ minutes old.
- Cloud fix found while drawing the mock-ups: the first cloud shape touched the top of its drawing box so its outline was clipped flat; the symbol is now shifted inside the box (viewBox 24, base at y 14.9). The alert uses negative margins so the temperature does not move when the alert appears.
- Checks run here (no device, no network): apps/clock/tests/WeatherParseTest.java 20 checks (fields, 12 hours from the next whole hour, sunrise/sunset, soon/now/none cases, 40% chance gives no alert, more than an hour away gives none, Light/Moderate/Heavy thresholds, end time, whole-window rain, wet 15-minute data with a dry code, across midnight, hourly fallback, month-end arithmetic, bad body, request string); apps/clock-ui/tests/test_pages.py now 38 checks including the weather page (7 columns, 12 bars, sun times), the alert text and its countdown, 30-minute expiry, raining now / no end in sight, 3-hour expiry, drops box geometry; NO_CONFIG build ok (versionCode 27, 9.3.0-weather2); previews weather-clock-rain, weather-clock-rain-now-night, weather-page-day/night refreshed.
- NOT tested: the live Open-Meteo request with the new parameters (this sandbox's proxy blocks open-meteo.com), in particular whether `minutely_15` / `forecast_minutely_15` are accepted for the clock's location (if not, the hourly fallback applies and the alert still works at hour resolution); the animation's CPU cost on the clock.
- To publish: `bash tools/update/make_update.sh "weather page and rain alert"` on the Dell, upload app-27.apk, manifest.sig, manifest.json (last). After install leave the clock powered 5+ minutes. If the weather is empty after the update, re-send the location with the adb broadcast.

## 2026-10-07 night — step 3 built: clock faces (v28)
- Faces per the scope page: Light and Ring beside the flip clock, each with day and night; long-press the clock (about 1 s, not the date) cycles flip -> light -> ring, remembered by the shell; night colour white (default) or amber, set by `adb shell am broadcast -n com.chris.hello/.FaceReceiver --es night amber` (DUMP-protected; also `--es face ring`). Chris had not yet answered "keep Light and Ring?" and "white or amber?"; built both faces and both colours so the answer costs nothing, with white as the default.
- index.html: `#lt` (Light) and `#rg` (Ring, SVG ring filled by the seconds with a transition that is switched off at the minute so it never sweeps backwards), `data-face` and `data-tint` on the html element, amber variables under `html[data-theme=night][data-tint=amber]`, long-press handler on the clock page (cancelled by movement, ignores the date), `window.__face`. MainActivity: `face()`, `nightTint()`, `setFace()`, `pokeFace()`; FaceReceiver.java; manifest 28 / 9.4.0-faces.
- Found in the previews: Light's numerals first started high enough for the rain drops to touch the top of a numeral at night; moved down (top 56 px, first glyph row at about y = 102, drops end at 92) and the date to 386.
- Checks (here, no device): test_pages.py (now covers the faces: default, light/ring carry the time, three long-presses cycle and are reported to the shell, short press / drag / press on the date change nothing, `__face` sets face and tint, unknown values ignored, amber only at night); NO_CONFIG build ok. Not checked: the real screen (Roboto Light, ring animation cost, long-press feel).
- To publish: `bash tools/update/make_update.sh "clock faces"` on the Dell; leave the clock powered 5+ minutes after the install.
- 2026-10-07 night, v29 (9.4.1-sunset): Chris asked for the night look to be automatic and to start at sunset each day. `isNight()` now uses today's sunrise and sunset from the weather data (`sunMinutes()`: trusted up to 36 hours old, ignored if missing or nonsense) and the old fixed 20:00 to 07:00 only as the fallback; a fresh weather push re-evaluates the look at once. The night backlight (`Android.setNight`) follows the same switch, so in winter it will drop at about 16:00 (flagged to Chris as an open choice). Tests: 8 new checks in test_pages.py (before and after sunset, after midnight, before and after sunrise, a winter sunset, fixed-hours fallback, 36-hour expiry), all passing; build ok. The amber/white choice is unchanged (still set over adb).
- 2026-10-07 night: Chris published v29 (which carries v27 weather page and rain alert, v28 faces and v29 sunset night) and reported that "check update" did not see it at first. Checked from the sandbox: GitHub served manifest versionCode 29 (published 15:04), app-29.apk 8,897,207 bytes with the sha256 the manifest states, and manifest.sig verified with the public key inside the APK (fingerprint 09b8b8f8…e216, identical to v25's), so the upload was correct; the likely cause was GitHub's raw cache (about 5 minutes) serving the previous manifest to the first check. A later tap on "check update" installed it: the clock now reports v29. Still to confirm on the clock: the faces, the weather location after the update, the rain alert and sunset night, and no rollback after the 15-minute health window.

## 2026-10-07 night — step 4 built: focus timer (v30)
- Built as agreed in the scope page (presets 2, 5, 10, 15, 20, 30, 45, 60 minutes; silent; no Spotify, alarm, tally or custom time; "Time is up" with Again and Done). New page `pf` between Lyrics and Weather (logical pages now 0 clock, 1 now playing, 2 lyrics while playing, 3 focus, 4 weather; dots 4 or 5); chip `#fchip` under the date (top 410 px; 332 px inside the ring on the Ring face; the Light face's date moved up to 372 px to make room); state machine in index.html (`FOCUS`, `fstart/fpauseToggle/fstop/ffinish/focusTick/renderFocus`) driven by the existing 1 s tick and by Date.now, so pausing and restarts are exact; finish moves to the Focus page and sets `focusBright`, which keeps `Android.setNight` false (full brightness at night) until Again/Done/Stop or 10 minutes; the idle return is held while the finished screen shows. MainActivity: `focusLoad()` and `focusSave()` (SharedPreferences "focus"); manifest 30 / 9.5.0-focus.
- Decisions made without asking (flagged to Chris): Done returns to the clock page; the finished screen clears itself after 10 minutes so the backlight cannot stay bright all night; tapping a preset while another timer runs is not offered (Stop first).
- Checks (here): test_pages.py now 88 checks, all passing, including: 8 presets, a 5-minute run to the end with a fake clock (05:00, 04:50 after 10 s, pause for 2 minutes holds the time, resume, finish moves to the Focus page, chip says "Time is up", setNight(false) at night), the finished screen staying 70 s, Again/Stop/Done, tapping the chip, 10-minute clearing, and restoring a running, an overdue and a paused timer from the saved state; swipe order now Now playing, Focus, Weather. NO_CONFIG build ok. Not checked on the real screen.
- To publish: `bash tools/update/make_update.sh "focus timer"` on the Dell (versionCode 30); leave the clock powered 5+ minutes after the install.

## 2026-10-07 night - step 5 built: voice to Alfred (v31)
- Alfred's Dell inbox is the SQLite table `whatsapp_inbox` (id, body, sent_at, received_at, state 'new', then triage and approval), so the new Dell service inserts rows there directly (id `clock.<uuid>`, body prefixed "[from the clock] "): no change to the Alfred repo. The host path of the container's /inbox-data volume still has to be found on the Dell.
- tools/voice/clock_voice_service.py: /transcribe (WAV in memory, faster-whisper, nothing on disk), /send, /health; X-Token secret, private peers only. tools/voice/test_service.py: 13 checks pass (token, bad/oversize audio, wrong format, row shape, no audio files left behind).
- Clock: DellVoice.java (record 16 kHz with software gain, Endpointer.java ends after 1.2 s pause / 8 s no speech / 15 s max, raw-socket HTTP to a private IPv4 only so cleartext stays banned for the rest of the app), VoiceReceiver (adb sets url+token), UI states thinking/heard (4 s auto-send, Send now, tap cancels)/sending/sent. Vosk code kept for the wake word. Checks: test_pages.py all pass (voice flow added), VoiceTest.java 14 checks, NO_CONFIG build ok, manifest versionCode 31.
- To publish: `bash tools/update/make_update.sh "voice to Alfred"` on the Dell, after the Dell service is running.

## 2026-10-07 evening - voice confirmed on the real clock (v31), Send now removed (v32)
- v31 published and installed; Dell service running under systemd (user unit clock-voice, env in ~/work/clock-voice/env, inbox file /opt/alfred-node/whatsapp-ingress/collector-data/whatsapp-inbox.sqlite3, clock at 192.168.0.15 pointed at http://192.168.0.161:8765 over ADB). Several phrases transcribed in 0.7-1.7 s (base.en) and filed to Alfred's inbox; Chris: words right at about 50 cm, 4 s review is fine.
- Journal lines were missing under systemd (stdout buffering): service now flushes each log line (commit 609f441).
- v32 (9.6.1-voice): the Send now button is removed (the 4 s countdown or tap-to-cancel only). test_pages.py all pass. To publish: `bash tools/update/make_update.sh "voice: no send now button"`.

## 2026-10-07 evening - step 6 built: wake word (v33)
- Decision from Chris: the wake word listens with music playing or not (not only when the clock is silent): music also comes from other sources.
- WakeWord.java (Vosk recogniser limited to "alfred" / "hey alfred" / [unk], words with confidence, energy gate so a quiet room costs no CPU, forced result every 5 s or 1.2 s after a partial containing "alfred" because continuous music never gives a silence endpoint, microphone released during voice sessions, 5 errors then stops), WakeLogic.java (accept rules), WakeReceiver (adb on/off), DellVoice waits for the microphone to be released, Speaker.duck (clock music to 20 % while listening), Voice.pinModel (model stays loaded while armed, no overlay messages), UI long-press on the mic + dot + toast. Off by default.
- Checks (here): WakeLogicTest 9 checks, test_pages.py all pass (long-press on/off, no recording started by a long-press, dot), NO_CONFIG build ok, versionCode 33. Unverified until it runs on the clock: grammar recogniser accuracy on the real mic, music/TV false triggers, CPU, RAM, heat.
- To publish: `bash tools/update/make_update.sh "wake word (off by default)"` on the Dell.

## 2026-10-07 evening - wake word confirmed on the clock (v33), music duck made stronger (v34)
- v33 on the clock: wake word armed, 'hey alfred' TRIGGER conf 1.00 music off, flow heard/sent to Alfred, cpu 2 % of one core in a quiet room; works with music playing. Chris: music should drop while Alfred listens.
- v34 (9.7.1-wake): the duck starts the moment the trigger (or mic tap) happens instead of when the listening screen appears, goes to about 4 % instead of 20 %, fades down in about 200 ms and back up in about 450 ms, and has a 25 s safety so it can never stay quiet. Only the clock's own speaker can be ducked. Build ok (versionCode 34); not tested on the clock.

- v34 published; Chris: live and all good (music fade works). All six steps of the 2026-10-07 roadmap are done. Open: a week of wake word false-trigger watching; optional full trigger log on :5557; updater v3 (boot-count watchdog) for the next flash; back up update_key.pem; Wi-Fi password rotation design.

## 2026-10-07 evening - Podcasts page built (v35)
- Chris use Pocket Casts for podcasts; chose option 1 (read-only lists). Decision made without asking (flagged): the Pocket Casts login lives on the Dell (env file), not on the clock; the clock reuses the voice service address and token.
- Endpoints taken from the Music Assistant Pocket Casts provider (api.pocketcasts.com: /user/login with email+password gives a bearer token, /user/in_progress, /up_next/list, /user/podcast/list, /user/episode; covers at static.pocketcasts.com/discover/images/280/<podcastUuid>.jpg). api.pocketcasts.com is NOT reachable from the sandbox, so nothing was run against the real service.
- Dell: tools/voice/pocketcasts_client.py (token reuse, relogin on 401, 90 s cache, stale-with-error fallback) and GET /podcasts in clock_voice_service.py (404 when not set up, 502 when Pocket Casts fails). Tests: test_pocketcasts.py 15 checks, test_service.py 13.
- Clock: Podcasts.java (fetch, 30 s throttle, keeps last good lists), DellVoice.request (generic GET/POST with HttpFail codes), logical pages renumbered (podcasts 3, focus 4, weather 5; weather stays on the last dot), UI two-column page with progress bars, page tests all pass (12 podcasts checks), previews day/night/stale. Build ok, versionCode 35.
- To publish: `bash tools/update/make_update.sh "podcasts page"` on the Dell, after adding POCKETCASTS_EMAIL / POCKETCASTS_PASSWORD to ~/work/clock-voice/env and restarting the service.
- Pocket Casts login confirmed on the Dell (Google-sign-in account, password set via 'forgot password'): /podcasts returns real lists. Up Next no longer repeats an episode already shown under Continue listening (Dell-side change only: git pull + restart clock-voice).

## 2026-10-07 evening - Podcasts page confirmed on the clock (v35); podcast player built (v36)
- v35 on the real clock: Podcasts page shows covers, titles, progress and time left (photo from Chris). The earlier 'nothing showing' was the first fetch not having happened yet.
- Chris: 'I want it to work exactly the same as Spotify player'. Built as v36: PodcastPlayer.java (MediaPlayer on its own thread, redirects followed by us and http upgraded to https, pushes the same window.__state / __art / __queue as the Spotify layer and answers the same commands via MainActivity.command), Podcasts.find/queueWithout/dropLocal, UI: S.kind 'podcast' (back 15 / forward 30 icons, no lyrics page, device button inert, queue and Podcasts rows tappable, a swipe ending on a row is not a tap).
- Decisions made without asking (flagged to Chris): prev/next become back 15 / forward 30 for podcasts; queue sheet rows play the episode; auto-advance to the next Up Next episode; progress and played are written to Pocket Casts through the Dell (POCKETCASTS_WRITE=0 turns that off); Spotify and podcasts never play together (the newer one wins).
- Dell: pocketcasts_client.py gains episode_url, progress, finished (+ up_next/remove), snapshot has url, podcast uuid and a 20-item queue; service endpoints POST /podcasts/progress, /podcasts/done, GET /podcasts/url. test_pocketcasts.py 29 checks, test_service.py 13. Page tests all pass. Build ok (versionCode 36). Not testable here: MediaPlayer streaming, redirect handling, the live write calls.
- To publish: pull + restart clock-voice on the Dell, then `bash tools/update/make_update.sh "podcast player"`.

## 2026-10-07 night - podcast playing in another Pocket Casts app (v37)
- Chris tried v36 (play on the clock) but wanted something else: when he plays a podcast in Pocket Casts on his phone or Macbook, the clock should show the podcast player page by itself, laid out like the Spotify page with podcast artwork, and the episode title, podcast name and description instead of the controls. He also noticed the episode playing on his phone appears as the top of Up Next.
- Built v37: Dell phonewatch.py (poll Up Next top + saved position, activity rules, 5 minute hold, own-write suppression so the clock does not mirror itself, show notes to plain text), GET /podcasts/now, journal lines for tuning; clock: remoteTick every 15 s, applyRemote pushes the same window.__state with kind 'remote' + desc, cover via window.__art (680 px picture first, 280 px fallback), Spotify/clock-player take precedence; UI: np.remote layout (title 3 lines, show, scrollable description, controls hidden, no lyrics page).
- Not tested against the real service: sandbox cannot reach Pocket Casts. Unknown until real use: how often the phone app syncs its position (decides how well 'playing' versus 'paused' can be told) and whether 680 px covers exist at static.pocketcasts.com (falls back to 280 px).
- Checks (here): test_phonewatch.py 24, test_pocketcasts.py 30, test_service.py 13, test_pages.py all pass (remote screen checks added), build ok (versionCode 37).
- To publish: pull + restart clock-voice on the Dell, then `bash tools/update/make_update.sh "podcast from phone on the clock"`.

## 2026-10-07 night - player pages only while something plays (v38)
- Scoped with Chris (answers: remove the Podcasts list page; a paused player holds for a minute). Built: pageVisible/updatePages (replaces updateLyricsPage) so the Now playing page (p1) and lyrics page (p2) are in the track only while something plays or within the 1 minute hold; hidden pages fall back to the clock page, sheets close; __state shows the pages before the auto-jump from the clock page. Podcasts list page, its JS/CSS/previews and tests removed; page numbering back to 0 clock, 1 now, 2 lyrics, 3 focus, 4 weather; the 5-minute list refresh in the shell removed.
- Consequence flagged to Chris: the clock-side podcast player (v36) has no way to start now (it was started from the list page); code kept, parked. Also lost: opening Now playing while idle to pick a device and start Spotify on the clock.
- Checks (here): test_pages.py 125 checks all pass (idle 3 dots, appear/go, grace, jump rules, remote podcast screen), Dell suites unchanged, build ok (versionCode 38).
- To publish: `bash tools/update/make_update.sh "player pages only while playing"`.

## 2026-10-08 - fix: v37 and v38 shipped without the shell part of the phone-podcast display (v39)
- Symptom (Chris): playing a podcast on the phone, the clock did nothing. The Dell's /podcasts/now said active with the right episode, cover and description; the clock was on v38.
- Cause: my v37 edit script changed MainActivity.java in memory but never wrote it back. The page (index.html), Podcasts.now() and the Dell watcher were committed; remoteTick/applyRemote/the Spotify-push gate were not, and the build passed because the compiled sources had not changed. So the clock never asked the Dell. v37 and v38 therefore had the display page but nothing feeding it.
- Fix (v39, 9.11.1-podcast-display-fix): the missing MainActivity code applied and verified present (grep shows remoteTick/applyRemote/remoteShown), plus a status line `PHONE PODCAST <what the Dell said>` in the log view (hold the page dots) so the clock's side can be read. Build ok. Lesson: after scripted edits check `git diff --stat` lists every file meant to change.
- To publish: `bash tools/update/make_update.sh "fix: show podcasts playing elsewhere"`.

## 2026-10-08 - phone podcast display confirmed on the clock (v39)
- v39 published to the right repo (the first upload went to the code repo by mistake; the update repo is chrispayneseo/spotify-lonovo, top level, `main`). Installed; Chris: it works, about 18 seconds from pressing play on a new episode to the clock showing it (Dell idle poll 20 s via POCKETCASTS_POLL_IDLE=20 in ~/work/clock-voice/env, clock asks every 15 s).
- Known limits unchanged: new episode starts are caught quickly; resuming the same episode, play versus pause, and late syncs are not reliable (Pocket Casts has no live playing signal); bridge app on the phone parked.
- Dell now headless-ready: ssh from the Mac (`ssh chris@alfred.local`, key login only), Ethernet 192.168.0.155 (router reservation still to be made), lid ignored, sleep masked, containers unless-stopped. Clock voice address set to http://192.168.0.155:8765.

## 2026-10-09 - product audit (read-only review) + one small fix
- Whole-repo audit done from the cloud container (no device, no network to the Dell). Existing tests re-run: `apps/clock-ui/tests/test_pages.py` 125 ok / 0 fail (needs `pip install playwright`), `tools/voice/test_service.py` 14, `test_pocketcasts.py` 30, `test_phonewatch.py` 24. The Java tests (`apps/clock/tests/*`) were NOT run: they need an org.json jar and Maven Central rate-limited this container.
- Checked: `app-39.apk` has no config.json, its sha256 matches `manifest.json`, and `manifest.sig` verifies (RSA-3072, key fingerprint 09b8b8f8...) against the `update_pub.der` inside that APK.
- Fix: `clock_voice_service.py` `guard()` compared the X-Token header as str; a non-ASCII value raised TypeError, dropped the connection and printed a traceback. It now compares UTF-8 bytes and answers 401. Regression check added to `test_service.py` (fails on the old code with RemoteDisconnected, passes now).

## 2026-11-30 - Flights map page (v55) built in the cloud sandbox; no device writes
- Built: `tools/voice/flights.py` (+ `/flights` in `clock_voice_service.py`), `apps/clock/src/com/chris/hello/Flights.java` (+ hooks in `MainActivity.java`: `Android.flights()`, `Android.flightsRefresh()`, `window.__flights`, log line), the map page in `apps/clock-ui/index.html` (page 5, after Weather), tests, previews. Manifest bumped to versionCode 55, "9.12.0-flights". Nothing published, nothing flashed, nothing written to the clock.
- Design choices: reuse the Dell voice service (its address, token, home-network guard and systemd unit) instead of a new service, so there is nothing new to set up on the clock; free sources only (airplanes.live + adsbdb); the map centre lives only in the Dell's environment; v55 draws rings, not a basemap (next step).
- Tests run: `tools/voice/test_flights.py` 23 ok; `tools/voice/test_service.py` 14 ok; `apps/clock-ui/tests/test_pages.py` all pass including the new flights block. `Flights.java` was type-checked against stub Android classes only; the real build needs the Dell (`apps/clock/build.sh`). The sandbox cannot reach airplanes.live, adsbdb or Open-Meteo (no response), so the live replies are untested.
- Found by the tests: the first version of the page hook sat in the wrong function (the art-theme code, not `showPage`), so the map never started drawing after a swipe; moved. Mock and test coordinates are an arbitrary point (10, 10), not a real location.
- To do (Chris): on the Dell set `FLIGHTS_LAT`/`FLIGHTS_LON`, restart `clock-voice`, check `/flights`; build v55, publish with `tools/update/make_update.sh`; judge on the clock: smoothness, CPU, tap accuracy. Then decide on the basemap step.
## 2026-11-28 - fix: screen flickers to the clock face and back while Spotify/podcasts play (v52)
- Symptom (Chris): while Spotify or a podcast plays, the screen occasionally and randomly jumps back to the clock face, then returns to the player.
- Cause (from the code; not yet seen in a device log): one empty answer was treated as "nothing playing". Spotify `playerState()` returns null on a 204, an empty body or `item == null` (seen around track changes, ads and device handoffs), and `push(null)` sends `idle:true`; for a podcast in another app the Dell's `phone_head()` can be momentarily empty, so `/podcasts/now` says inactive and `applyRemote(null)` sends `idle:true`. The page dropped the player pages at once, and the next good poll jumped back (`!wasPlaying && page === 0`).
- Reproduced as a failing page test (one idle push while playing sent the screen to the clock), then fixed in `window.__state` (apps/clock-ui/index.html): while something is loaded, an idle push only counts once it has lasted 20 s (IDLE_GRACE_MS; a 1 s timer applies it when no further push arrives). A real Spotify stop is a paused state, not idle, so it is unchanged; a podcast stopped on the clock itself now clears after about 20 s.
- Checks (here): test_pages.py all pass (new idle-blip check; three older idle checks now wait out the grace). Not run: Java tests, build. Not verified on the clock.
- Version: first written as v40 on a stale v39 checkout; the Dell's real line (branch claude/wizardly-dirac-40xb3l) was already at versionCode 51 (2.1), and the clock only installs a higher versionCode. The fix was merged onto that line and shipped as versionCode 52 (2.1.1-idle-grace); the new check in test_pages.py uses the newer page layout (Now playing is slot 2, 7 dots while playing, 5 idle). Lesson: before building, check the Dell's branch and versionCode, not the cloud session's checkout. To publish: `bash tools/update/make_update.sh "fix: no flicker to the clock on a brief empty player answer"` on the Dell.
- If it still flickers on v40: look at the log view (hold the page dots) for `clock window focus LOST/GAINED`, activity stop/start and WebView watchdog restarts; those would point away from the idle path.

## 2026-11-28 - design review of the clock views: eight fixes, not yet released
- Reviewed all views at 800x480 (desktop render with mock data; not seen on the clock). Fixed in apps/clock-ui/index.html, each with a check in test_pages.py (all pass; the new checks fail on the old page):
  1. Focus timer: countdown 100 -> 84 px so it sits inside the ring (it touched the stroke).
  2. Lyrics: the dimmed lines are never bigger than the active line (a long active line is shrunk to fit and used to end up smaller than its neighbours).
  3. Weather at night: the moon moved right of the tabs (it sat under "Air & UV").
  6. Agenda: the next event's countdown has a unit ("25 min until start").
  7. Football match tab: the last result sits under a "Last result" heading.
  8. Phone podcast page: read-only progress bar with time elapsed/total, and a line "Playing on another device".
  9. Weather chart: rain labels 12 -> 14 px without the % sign, a "% chance of rain" caption at whichever end of the row is free, a background halo on the high/low labels so the line no longer runs through "10 deg".
  10. Page dots: the active page is a 26 px pill, the others 9 px dots at higher opacity (the Aurora/Prism/Obsidian styles already had pills).
- Not done (not asked for): the cloud smudge on white (4), the cut-off settings tile (5), deck tiles, now-playing contrast, focus idle affordance (11-13).
- Version left at 52 (2.1.1-idle-grace); nothing built or published. These changes ride along in the next release (v53). Lesson from this round: look at the render, not just the tests - two of my own edits (percent labels touching, a push() outside an if) only showed up in the screenshot.

## 2026-11-29 - Podcasts page (read-only), built
- Chris approved (design: docs/superpowers/specs/2026-11-29-podcasts-page-design.md, plan: docs/superpowers/plans/2026-11-29-podcasts-page.md). Last played, Up Next and new episodes from the library; nothing plays, nothing is tappable. Task 1 (Dell snapshot: `latest`, `new`, `newError`) and Task 2 (the page) done test-first; suites: test_pocketcasts 40, test_service 14, test_phonewatch 24, test_pages all pass.
- Ruling: placed after Weather and before Football, not after Agenda as the spec said, so the Now playing slot (and the flicker fix around it) does not move; one number in `ORDER` to change. Older page tests only needed their dot counts (+1) and the Football position updated.
- Track widened 6400 -> 7200 px (nine pages can now be visible at once).
- Not verified (cannot reach Pocket Casts from here): `/user/history`, `/user/new_releases` (field names, date format; the Dell tolerates ISO or epoch dates and keeps entries it cannot date), cover URLs loading in the clock's WebView.
- Not released: no versionCode change; goes out in v53 with the design-review fixes and the idle-grace work already published as v52.

## 2026-11-29 - Start Spotify from the clock, built (not released)
- Chris approved the design and said go ahead; plan docs/superpowers/plans/2026-11-29-spotify-start-from-clock.md, executed test-first in four tasks. Task 1: `SpotifyStart` (filler stripping, search ranking, recents tiles, device pick, play bodies) and `TokenSwap` (candidate-then-promote token choice) with 35 desktop Java checks. Task 2: `StartFlow` (search, play, queue, tiles on one background thread), new `Spotify` calls, bridge methods (`spAvailable/spSearch/spPlay/spQueue/spRecents/spRecentsRefresh`), `SpotifyReceiver` (DUMP-protected, token via a pushed file), APK builds here. Task 3: the Play page, the results overlay and "Add a song" in the page, ~35 new page checks. Task 4: `spotify_probe.py login --start-scopes` and OPERATIONS.md.
- Environment note: the Android build tools and test jars are installable here (`apt-get install libandroid-json-org-java android-sdk-platform-23 dalvik-exchange aapt apksigner zipalign`), so Java tests now run in the cloud session and the APK builds (`NO_CONFIG=1 bash apps/clock/build.sh`); earlier audits could not run them.
- Rulings: the queue button shows whenever a Spotify song plays (so the first song can be added to an empty queue); the small global Alfred mic stays (Chris's "no mic button" read as: add none on Now playing); `TokenSwap.rotate` added for Spotify's occasional rotated refresh token; the Podcasts page keeps its slot after Weather.
- Not verified (no route to Spotify from here): real response shapes for recently-played, search and lookups; the clock's speaker waking on a play request; Whisper accuracy on artist names. First run on the clock decides.
- Version still v52 (no versionCode change). It ships in v53 with the design-review fixes and the Podcasts page, only when Chris says. The sign-in and token swap come after v53 is installed (OPERATIONS.md, Start Spotify from the clock).

## 2026-11-29 - v53 (2.2.0-play-podcasts) version bump, ready to publish
- Chris asked for v53 and a release. versionCode 53, versionName 2.2.0-play-podcasts. v53 carries: the Podcasts page (read-only), the Play page with voice search and Add a song (Spotify start from the clock), the design-review fixes (focus ring, lyric sizes, weather moon and chart, agenda unit, football label, phone-podcast progress bar, page dots) and the earlier idle-grace fix (already in v52).
- Publishing is done on the Dell and by hand on github.com (this session cannot reach either): pull, restart clock-voice, `bash tools/update/make_update.sh "..."`, then upload app-53.apk, manifest.sig, manifest.json to chrispayneseo/spotify-lonovo (APK first, manifest last). Afterwards the Spotify sign-in and token swap (OPERATIONS.md, Start Spotify from the clock) for the recent tiles.

## 2026-11-29 - v53 published and confirmed
- v53 (2.2.0-play-podcasts, app-53.apk sha256 236d49f5...81d0a) published to the update repo; Chris: live and looks good (installed on the clock; Podcasts page and the Play page seen).
- Still to do: the one-time Spotify sign-in + token swap for the recent tiles (OPERATIONS.md, Start Spotify from the clock); first real use of Say it / Add a song; confirm the idle flicker (v52 fix) is gone after a few days; check the Podcasts page's new-episodes list against the real Pocket Casts account.

## 2026-11-29 - the clock is laggy on swipes and on the control panel (investigation, v54 = first fix to test)
- Symptom (Chris): swiping between screens and dragging the control panel down is not smooth.
- Evidence gathered with `adb shell dumpsys gfxinfo com.chris.hello` (frame stats; summary script tools/perf/framestats_summary.py): memory fine (570 MB free of 998); idle is quiet (about 2.5 frames/s); the page's own work is tiny (record 0.3 ms, layout 0.1 ms) and the GPU wait is about 1 ms; the cost is the WebView's own drawing on the render thread ("issue", 13.6 ms median, spikes to 160 ms), so one frame nearly fills the 16.7 ms budget before anything extra. Not first-time painting (lap 2 no better than lap 1). Not the weather effects (Reduce effects did not help).
- Pages compared (15 s of swiping each, effects normal): Agenda<->Focus median 17.9 ms/frame (90th 30); clock<->Agenda median 37.8 ms (90th 91). So the clock page is the expensive one. (A third run with Reduce effects on was slower still, 104 ms median, but it ran last and is not trusted: the chip may have been hot.)
- Hypothesis H2: the flip clock keeps a permanent 3D-transformed "leaf" per digit (transform-style preserve-3d, backface-visibility hidden, rotateX), so four always-present composited layers with extra render passes make the clock page costly to draw; only that page has them and Reduce effects does not touch them.
- v54 (2.2.1-flip-leaf): `.leaf{display:none}`, shown only while a digit flips (`.leaf.go{display:block}`); page tests added (leaves hidden at rest, only the flipping digit shows one, hidden again, the time still lands). To verify on the clock: rerun test Y (swipe only between the clock and Agenda, effects normal; before: median 37.8 ms, 90th 91.4 ms, issue 16.7 ms).
- Next suspects if Y does not improve: `.page{isolation:isolate}`, the track's `will-change: transform` on a 7200 px layer, the control panel's full-screen overlay and large shadow, the masked cloud layers.

## 2026-11-29 - v54 measured: the clock page is much lighter to draw
- Test Y again on v54 (15 s of swiping between the clock and Agenda, effects normal), before -> after: median total 37.8 -> 11.5 ms; issue (WebView drawing) 16.7 -> 6.3 ms; queue wait 11.1 -> 0.1 ms; 90th percentile total 91.4 -> 69.0 ms; worst 162 -> 114 ms. So the permanent 3D flip leaves were the main fixed cost of the clock page (hypothesis H2 confirmed for the median); the tail (90th 69 ms, worst 114 ms) is still stuttery, so something else adds occasional long frames.
- Still to measure after v54: the control panel pull (test 3 before: median 22 ms, 99th 150 ms) and how it feels. Next suspects for the tail: weather-effect pause/resume on every page change, the page-name toast, `.page{isolation:isolate}`, the track's will-change layer, the control panel's full-screen overlay and shadow.
- Same day, after Chris's `git log` from the Dell showed his line is v54 (2.2.1-flip-leaf), well ahead of this branch (which was based on the v39-era main): merged `origin/claude/dreamy-brahmagupta-iz68eg` (94791b4) into this branch, took the Dell line's versions of `index.html`, `MainActivity.java`, `AndroidManifest.xml` and `test_pages.py`, and re-applied the flights work on top: page id 10 added to `ORDER` after Weather, track widened to 8800 px, flights hooks in `MainActivity.java`, range buttons moved to y=44 (below the 36 px control-panel pull zone), flights test block re-added (slot computed from the dot count). Manifest is now versionCode 55, versionName 2.3.0-flights. Re-run here: `test_pages.py` all pass (whole Clock 2.x suite plus the 18 flights checks), `test_flights.py` 23, `test_service.py` 14, `test_phonewatch.py` 24, `test_pocketcasts.py` 40. Previews re-rendered.
- 2026-11-30, first Dell run: `FLIGHTS_LON` had been typed with a trailing degree sign, `from_env` returned None silently, `/flights` answered 404 and the journal had no `flights on` line (found by masking the digits: `grep FLIGHTS_ env | sed 's/[0-9]/#/g'`). `from_env` now forgives a degree sign, quotes and spaces, and logs `flights OFF: ...` when the variables are set but unusable (silent only when both are unset). `test_flights.py` 26 checks.
- 2026-11-30, Dell: airplanes.live answered 403 to the Dell (plain curl too); adsb.lol answered 200. With `FLIGHTS_SOURCE=https://api.adsb.lol/v2` `/flights` returned real aircraft (type and registration filled, positions, speed, track, vertical rate): the position parsing matches the live service. The adsbdb detail (airline, route) still to be confirmed from a second poll. adsb.lol is now the default source.

## 2026-11-30 - Flights basemap (v56) built in the cloud sandbox; no device writes
- Built: `tools/voice/basemap.py` (Overpass download with mirror fallback, projection to centre-relative hundredths of a nautical mile, Douglas-Peucker simplification, clipping to the radius, tiers: coast / major roads / minor roads / rail / runways / places; size loop to 600 KB; no lat/lon in the output), `/flights/basemap` in the service via `Flights.basemap_bytes()`, `Flights.java` map fetch + file cache (new `Sink.map`, `DellVoice.request` with a larger read cap because the old 64 KiB cap would have cut the map), `Android.flightsMap()`, and the page: off-screen canvas built once per range/colours/map, copied each frame, town labels with collision skipping, OSM credit. Manifest versionCode 56, "2.3.1-basemap". Nothing published, nothing written to the clock.
- Tests: `test_basemap.py` 24 ok, `test_flights.py` 26 ok, `test_service.py` 14 ok, page tests (new basemap block). The sandbox has no network, so the real Overpass reply is untested; the converter follows Overpass's documented `out geom` shape.
- To do (Chris): `git pull`, restart `clock-voice`, run `basemap.py build --env ...`, `stats`, build v56, publish; judge the clutter and the look on the real clock.

- 2026-11-30, Dell: first real `basemap.py build` (25 nm circle): 582 KB after two size-loop steps (tolerance 0.04 nm), coast 468, major 9985, minor 13127, rail 2963, runways 101, places 140; the service served it.
- Chris asked for the map to fill the whole screen with the radar overlaid. Changed (still v56, not yet published): the page paints the basemap into a 1140x480 off-screen canvas (rectangle, not circle; wide enough for the card's slide) and copies it each frame; rings/compass are an overlay in muted colour, and the map outside the outer ring is dimmed (alpha 0.4); planes are drawn anywhere on the screen and the title counts "N aircraft in view"; title as a pill, note/credit with a halo. Data: basemap.py is two-tier (main tier 46 nm, detail tier 24 nm, tolerance x1/x2/x4 by distance from the clock, cap 900 KB), flights radius default 40 nm, max aircraft 100. The Dell must `git pull`, restart `clock-voice` and re-run `basemap.py build` (the old 25 nm file leaves blank corners at 20 miles).
- 2026-11-30, Chris asked for the range selector to be automatic: Auto chip added (default on), picks the smallest of 5/10/20 miles with a plane inside it (20 when none), debounced (6 s same answer, 15 s between changes, no zoom-out while a plane is inside the current ring, frozen while a card is open or data is stale, applied at once on entering the page or tapping Auto); tapping a distance pins it until Auto is tapped; both remembered in localStorage. Preview `?fmi=` pins a range. Page tests extended (auto picks 5, widens to 20 after a delay, narrows back, pin holds, Auto resumes).

## 2026-11-30 - Departures page (trains + buses on one page), built in the cloud sandbox; no device writes
- Chris wanted trains and buses on ONE page (replacing the earlier plan of separate Trains and Buses pages). Built: `tools/voice/trains.py` + `/trains` and a combined `/departures` route in the service (each source fails on its own), `Departures.java` (+ `MainActivity` hooks `Android.departures()`, `Android.departuresRefresh()`, `window.__departures`, log line), page id 11 after Flights (track 9600 px, `ORDER` [..., 10, 11, 8, 6]) with a trains panel and a buses panel, tests, previews. Still manifest v56 (unpublished).
- Research: Rail Data Marketplace Live Departure Board (free key, `x-apikey`, rate-limited, exact URL from the product's Specification tab, unverified reply shape); bus source candidates: Traveline NextBuses (free to 180,000 hits per 6 months, then GBP 0.96 per 1000), TransportAPI and TransCAPI small free tiers, bustimes.org only by scraping (avoided). The bus fetcher is NOT written yet: it needs Chris's choice of source, stops and directions. The page already renders bus data from a defined shape (see OPERATIONS.md).
- Tests: `test_trains.py` 41 ok; page suite re-running at the time of writing (see the next entry).
- 2026-11-30, bus stops from Chris: flag codes hamapmjw and hamapmga; ATCO codes 1900HA100230 and 1900HA100229 (he looked them up on bustimes.org; this sandbox cannot reach bustimes.org or Traveline, so the stop names and routes are unknown to me). Built `tools/voice/buses.py` (SIRI Stop Monitoring, namespace-blind parser, daily cap with a persisted counter, https-only, credentials never logged) and `/buses`; `test_buses.py` 36 ok. The 2026 TransportAPI announcement says NextBuses moved to TransportAPI (SIRI-SM over POST): the real URL/login are for Chris to take from the provider's docs. Page fix: the footer now warns for a bus part with an error and old data too.
- 2026-11-30, Chris pasted Traveline's NextBuses text: TransportAPI runs it; free plan 30 requests/day, paid plan needs a card and choosing the NextBuses plan; real-time coverage list by ATCO area. Changed `buses.py`: default daily cap 25 (was 500), TTL 180 s (was 90), `BUSES_QUERY` for credentials in the query string, the URL still never logged, buses that have already left are dropped even from an old answer. `test_buses.py` 39 ok. Page suite confirmed green for the bus-footer fix (dd6be44).
- 2026-11-30, Chris has his TransportAPI app_key (and app id). Added `tools/voice/buses_probe.py`: one request from the Dell with a safe printout (status or failure kind, size, understood services or the start of the reply; every secret from the env file masked), so the URL and login style can be found by trial without pasting secrets. `test_buses.py` 43 ok (masking of URL/key/app id/password in success, refusal and non-SIRI cases).
- 2026-11-30, Chris asked what BUSES_URL is; the SIRI address is in TransportAPI's NextBuses docs (not readable from the sandbox). Added a second format, `BUSES_FORMAT=json`, for TransportAPI's ordinary live-bus JSON API (`/v3/uk/bus/stop/{atco}/live.json`, `nextbuses=yes`; from memory, unverified): one GET per stop, tolerant field reading (grouped by route or a plain list, `best_departure_estimate`, `source`, `status`), same output shape for the page; `http_post_xml` does a GET when there is no body; the probe works for both formats. `test_buses.py` 55 ok (including a local-server check that json sends a GET and siri a POST).
- 2026-11-30, Chris pasted TransportAPI's whole documentation page. (It contained his real app_id and app_key because he was logged in: told him to regenerate the key; the values were not used or stored.) Findings: NextBuses is `POST https://transportapi.com/nextbuses` (SIRI-SM; request namespace `http://www.siri.org.uk/` with optional MaximumStopVisits and PreviewInterval; reply uses DirectionName and has no Monitored flag); the ordinary `GET /v3/uk/bus/stop_timetables/{atco}.json?live=true` blends in NextBuses/Countdown live data and is JSON (`departures.all`, `status.cancellation.value`, `source` like "tnds, Countdown instant"); credentials go in the query (`app_id`, `app_key`) or the headers `X-App-Id` / `X-App-Key`. Changed `buses.py` to match: request namespace and limits, DirectionName, live inference without a Monitored flag, JSON nested times and status dict (a dict status previously contained the word "cancel" for every item: fixed), source-token live rule, `BUSES_APP_ID`/`BUSES_APP_KEY` headers. `test_buses.py` 65 ok.
- 2026-11-30, FIRST REAL REPLY from TransportAPI (Dell, `buses_probe.py`, json format, stop 1900HA100230): HTTP OK, 4088 bytes, parsed: stop name 'Chambers Avenue', 5 services (lines 4 and 5, to Southampton/Eastleigh), all marked live including ones 35, 45 and 70 minutes away: suspicious, so the "live" rule (any source token besides tnds) may be marking timetable fallbacks live. Added `buses_probe.py --detail` to print the raw aimed/expected/best/source/cancellation fields so the rule can be checked against the real data. `test_buses.py` 66 ok.
- 2026-11-30, `buses_probe.py --detail` on the Dell showed the real fields: source "tnds, Vix" on every item (so useless for deciding live), `expected=None` on later buses, and `best_departure_estimate` equal to the timetable time when nothing is predicted. Rule changed: live = an expected time is present (best_departure_estimate no longer used). Both stops are named "Chambers Avenue" (1900HA100230 towards Southampton/Eastleigh, 1900HA100229 towards Romsey): label them in BUSES_STOPS. `test_buses.py` 67 ok (includes a case shaped like the real reply).
- 2026-11-30, FIRST REAL /departures on the Dell: both stops answered (labelled To Southampton and To Romsey, 5 services each, live/late/timetable mixed correctly), env file checked (all settings present after Chris deleted and restored a line). Found before building v56: the clock's 10-minute "does the page exist?" check called the full /departures, which would have spent the whole 25-a-day bus allowance in the background. Fixed: `/departures?check=1` answers from the Dell's settings with no provider request; `Departures.check()` uses it; the page exists on `{exists: true}` and fills in when opened. Also the Dell now refreshes a stop less often while its next bus is more than 20 minutes away (35% of the wait, up to 15 min). Tests: `test_buses.py` 69, `test_trains.py` 43; page suite re-running at the time of writing.
- 2026-11-30, Chris: "we only need to worry from 7am to 8pm". Added `DEPARTURES_HOURS` (default 7-20): the combined `/departures` answers `{quiet: true, from, until}` for trains and buses outside the hours and asks no provider; `?check=1` unaffected. `test_trains.py` 58 ok. Page change (quiet message) follows once the running page suite finishes.
- 2026-11-30, Chris: in the quiet hours show just the schedule, live bus times only 07:00-20:00. Dell side built and tested: outside the hours `/departures` returns the timetable-only view (`sched: true`, from/until) for buses (JSON format: `live=false`, `to_offset=PT10:00:00`, 3 h cache, separate cache from the live view) and trains (plain board, 30 min cache); SIRI-format buses keep the "quiet" placeholder. `test_buses.py` 75 ok, `test_trains.py` 61 ok. The page change (Scheduled chips, "Timetable only" footer) follows when the running page suite finishes.
- 2026-11-30, page side of the timetable-only quiet hours: trains with `state: sched` show time, destination, operator and a "Scheduled" label; a `sched` part has the footer "Timetable only · live times 07:00 to 20:00" and is never "out of date"; the earlier "Quiet hours" message stays for sources with no timetable view. Preview `apps/clock-ui/preview/departures-timetable-night.png`. Page suite running at commit time.

## 2026-11-30 - Stream Deck page only while a laptop is connected (v56)
- Chris: "the stream deck page only shows when it is connected to a laptop". "Connected" = the existing meaning of the deck's target: a configured Mac that reports `docked` and has been heard from within 35 minutes (`dkTarget() !== null`). `updateDeckShown()` now needs that (it used to need only `DK.known.length > 0`), is re-checked every second by the main tick and right after each Mac state, so the page appears when a Mac docks and goes when it undocks, goes offline or falls silent for 35 minutes (on the deck it returns to the clock; `homeSlot()` already ignores a hidden deck). Preview `?page=deck` unchanged.
- Tests: `test_deck.py` rewritten for the rule (set up but nothing docked: no page, content still rendered; docks: page appears; undocks / offline / 40 min silent: page goes; reports again: returns; restart with the deck remembered opens on it only when its Mac is still docked). That file was already stale against the v54 pages (6 failing checks on the Dell's own code: dot counts of 5/6 from before the agenda and podcasts pages, "football is last", two music checks); fixed the counts (6 pages without the deck, 7 with) and the page order (podcasts before football) while there.
- Found while testing the Departures timetable view: the old test swipes started on a Focus preset tile and a mouse "tap" started a 15-minute timer, which then finished after a one-hour fake-clock jump and pulled the page away; real touch swipes do not send that click. Swipes in the departures block now start above the tiles.
- Also running now: every test file of the v54 line (`test_lint`, `test_agenda`, `test_extras`, `test_football`, `test_fx`, `test_panel`, `test_pages`); until now only `test_pages.py` had been run on the flights/departures changes.
- 2026-11-30, Chris: "get rid of the focus timer, i dont use it". Removed from `index.html`: the Focus page (`#pf`), the clock-page chip (`#fchip`), the whole timer script (presets, ring, pause, finish, restore, preview `?focus=`), its base CSS, the night-brightness hook (`setNight(t === 'night')` without `focusBright`), the ring-gradient hook, the two `FOCUS.state !== 'done'` idle-return conditions, `renderFocus()`/`focusTick()` calls, the `want=focus` mapping; page id 3 is gone from `ORDER` and `pageVisible`, `pageCount()` base 6 -> 5. Left alone: Java bridge methods `focusSave/focusLoad` and the look themes' dead style rules (see OPERATIONS.md). Tests: the focus block and ring-width check removed from `test_pages.py`; dot counts and swipe orders updated everywhere (idle: 6 dots, playing: 7; deck 5/6); `test_agenda.py` and `test_football.py` (which already failed on your original code: they used the preview's idle push, which does not hide the player pages there) now load with `playing=0&play=off` and pass. Full run of all test files in progress at the time of writing.
- 2026-11-30, v56 READY TO BUILD (nothing published, nothing flashed). Final test status in the sandbox: page tests `test_pages` (all), `test_deck`, `test_agenda`, `test_football`, `test_panel`, `test_extras`, `test_fx`, `test_lint` all pass; Dell side `test_service` 14, `test_flights` 26, `test_basemap` 28, `test_trains` 61, `test_buses` 75, `test_phonewatch` 24, `test_pocketcasts` 40. Contents of v56 (2.3.1-basemap, versionCode 56): flights map with the full-screen basemap and Auto range; Departures page (buses live 07:00-20:00, timetable otherwise; trains ready, waiting on the rail account); Stream Deck page only while a Mac is docked; Focus timer removed. Dell steps: `git pull`, restart `clock-voice` (new departures hours and timetable view), rebuild the basemap (`basemap.py build --env ...`: the full-screen map needs the larger radius), then build and publish. Not checked anywhere yet: the full app build (Android SDK is on the Dell), the real clock's speed and tap accuracy on the new pages, real train data.
- 2026-11-30, Chris: the clock is already on v56 (the basemap build he published earlier), so the next build must be higher. Everything since then (full-screen map and Auto range, Departures page with the timetable view, Stream Deck only while docked, Focus timer removed) is now **versionCode 57, versionName 2.4.0-departures**. Earlier entries that call this bundle "v56" refer to the planned number before that was known. Lesson: ask what the clock is running before choosing the number (the installer only takes a higher versionCode).

## 2026-12-01 - Bin-day colon (for v58), built in the cloud sandbox; no device writes
- Chris's idea: the colon dots of the clock change colour for the bin period instead of a separate dot. Brown recycling, black household (pale ring), 14:00 the day before to 08:30 on the day, all three faces.
- New: tools/voice/bins.py (+ test_bins.py, 10 checks), route `/bins` in clock_voice_service.py, Bins.java (asks every 6 h, keeps last answer), page logic (`BN`, `setBin`, `window.__bins`, `data-bin` on the html element), apps/clock-ui/tests/test_bins.py (14 checks, previews in apps/clock-ui/preview/bins-*.png).
- Not done: versionCode is still 57 (bump when v58's contents are agreed), no APK built, nothing tried on the clock. The council page was not read (sandbox cannot resolve it); schedule is computed from one anchor date plus exceptions.

## 2026-12-01 - Rain cloud removed from the top right of the clock page (for v58)
- Chris: no raining cloud top right while it rains on the screen. Now, when a rain alert is showing or the current weather is rain/storm, the top-right strip shows only the temperature (no icon, no falling drops). The top-left text ("Raining now / Easing around 6 pm") and the rain on the screen stay. Other weather still shows its icon. Preview: apps/clock-ui/preview/rain-no-cloud.png. test_pages.py updated (drop geometry checks replaced by no-icon and temperature-at-right-edge checks).

## 2026-12-01 - Media and Status pages and the alert dot (v58, 2.5.0-home), built in the cloud sandbox; no device writes
- Chris asked for pages showing what is being looked for / downloading / new in Plex (titles shown) on one page, and "are things working" (broadband, who is home, Dell and clock health, Home Assistant, Plex, qBittorrent, Sonarr/Radarr) on another, plus an alert dot. Design: docs/superpowers/specs/2026-12-01-home-pages-design.md; plan: docs/superpowers/plans/2026-12-01-home-pages.md. The working branch was first merged with the newest line (`origin/claude/elegant-feynman-o5nyte`, 103 commits ahead).
- Dell: homecfg.py, media.py, status.py (+ test_homecfg 12, test_media, test_status, test_home_service), routes in clock_voice_service.py. Clock: HomeData.java, HomeHealth.java (+ HomeHealthTest, 7 checks), MainActivity wiring (bridge `homeMedia/homeStatus/homeRefresh`), Updater.heardAt; manifest 58 / 2.5.0-home. Page: pages 12 and 13, dot, tests test_home.py and test_alertdot.py; full UI suite (test_pages, test_deck, test_agenda, test_football, test_bins, test_extras, test_fx, test_panel, test_lint) passes.
- A real bug was caught by test_lint: the page already had a top-level `MD`; the new state objects are `MPG` and `SPG`.
- NOT verified: HomeData.java and the MainActivity/Updater edits were not compiled (the sandbox has no android.jar; Maven Central answered 429); nothing was tried on the clock; the Sonarr/Radarr/qBittorrent/Plex/Home Assistant reply shapes were not checked against real instances. The versionCode bump to 58 also covers the bin-day colon and the rain-cloud change that the docs already call v58: adjust the number/name if the release is cut differently. No APK built, nothing published, `manifest.json`/`manifest.sig` untouched (signing happens on the Dell).

## 2026-12-01 - Home pages live; internet check moved to the Dell
- Chris published v58 and it runs on the clock. Only the Broadband card showed "No data": the router's Home Assistant sensor (`binary_sensor.sagemcom_f3896lg_wan_status`) was apparently unavailable (not confirmed; its download-speed sibling was `unavailable`). Fix (Dell only, no clock update): `status.probe_internet` (TCP connect to 1.1.1.1 / 8.8.8.8 port 443, connect time = ping), the probe wins over the sensor, the sensor is the fallback and gives speed if configured, state changes are remembered for "since"; `internet_check` can be switched off in home.json. Also: qBittorrent 5.x login (204, any cookie name) and `localhost` accepted (earlier commit). Tests: test_status (new probe cases), test_homecfg.

## 2026-12-01 - Screen care (v59, 2.5.1-screencare): deck rest limit, stronger burn-in guard, night wipe
- Chris reported white smudges along text on all pages and a faint ChatGPT icon from the Stream Deck showing through the Status page. A clean `screencap` of the same page showed the panel, not the app, was holding the ghost (image retention). Built, as Chris chose: (1) the clock leaves the Stream Deck after 10 minutes untouched, (2) burn-in guard now up to 4 px every minute, (3) a 3-minute white/black wipe once a night from 04:00 (Chris picked 4am). Tests: test_screencare.py (18 checks), test_fx.py burn-in check updated to the new rule.
- Not verified on the clock; whether the wipe clears this ghost is unknown. Reduce effects made no difference to the streaks (Chris), so the streaks may be a separate panel/driver trait that this does not address.
- 2026-12-01, later: Chris tested brightness: the smudges appear only at top brightness (so panel/backlight, not the page). Added a brightness cap: manual slider tops out at 90 % (`BR_MAX`, `MAX_BRIGHTNESS`), part of v59. Auto brightness is the platform's and is not capped. Test: test_panel.py (far right = 90 %).
- 2026-12-01, later: Media columns scroll (Chris's request): Dell caps raised to 40 / 30 / 20 (Sonarr page size 200, Radarr 100, Plex 40), page columns scroll with `touch-action: pan-y`, header counts, unchanged columns are not rewritten so a refresh keeps the scroll position. Tests: test_media (new caps), test_home (scroll checks; shown to fail on the old page). Version 60 / 2.5.2-media-scroll.
- 2026-12-01, later: "Looking for" no longer lists items that are already in the Sonarr/Radarr download queue (Chris's request): per episode/film id from the queue, paused/failed/warning items stay listed, queue unreadable = nothing hidden, queue page size 200. Dell only. Tests: test_media (7 new checks).
- 2026-12-02: gluetun lost its VPN login overnight (AUTH_FAILED), qBittorrent never started and the clock's qBittorrent light went red; fixed on the Dell (re-saved the VPN credentials, restarted gluetun, qBittorrent); gluetun is now excluded from Watchtower (label enable=false) and runs `latest`; pinning to v3.41.3 failed with `Network unreachable` here and was rolled back. Also: v60 (scrolling Media columns) and the work calendar are live on the clock.
- 2026-12-02: top strip on the Media and Status pages (v61, 2.5.3-page-strip): summary left, time right (Chris's request: time on the right, summary on the left; no weather). Tests: test_home.py.

## v61 (2.5.3-page-strip): IN PROGRESS, NOT BUILT OR PUBLISHED YET
- Chris asked (2026-12-02) to keep v61 open so more can be added to it. versionCode 61 / versionName 2.5.3-page-strip are already in apps/clock/AndroidManifest.xml: further changes go into v61 WITHOUT bumping the number, until v61 is built with `make_update.sh` and uploaded. After that, the next change is v62.
- Contents so far (v60 was published with the scrolling Media columns): the top strip on the Media and Status pages (summary left, time right), commit e944885.

