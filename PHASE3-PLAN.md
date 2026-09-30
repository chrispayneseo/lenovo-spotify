# PHASE 3 PLAN — can a custom APK run? (2026-09-30)

Status: PLAN ONLY. Nothing here has been run. Every step that writes to the device needs Chris's explicit
"yes" for that exact command (CLAUDE.md rule 1), after the rule-4 disclosure (command, what changes, undo, backup).
Rule 2 still applies: never write nvram, nvdata, persist, proinfo, protect1, protect2, seccfg, preloader or lk unless
Chris names the partition.

Gate (from the hack plan): a hello-world APK I built shows full screen on the clock. If it passes without image
changes, Phase 4 shrinks. If blocked, stop and decide.

## What is different from the original plan
The original Phase 3 assumes `adb` already works. Our notes (repo USB.md, unverified beyond that): on the stock build
**ADB is only enabled when AVB is unlocked**, and unlocked AVB reportedly means "keys cannot be read from RPMB so the
device cannot complete setup". So getting ADB is the first problem, and the obvious way (AVB unlock) is a write that
we cannot fully back up (RPMB was not dumped). Everything below is ordered by reversibility.

## Step 1 — Offline analysis of our own dumps (NO device, NO writes)  [do this first]
Closes Phase 1's missing getprops without ADB, and answers most Phase 3 unknowns. Read-only loop mounts of the dump
files; `noload` stops journal replay; the final checksum proves nothing in `dumps/` changed.
```
cd ~/lenovo-spotify
file dumps/partitions/system_a.bin dumps/partitions/vendor_a.bin dumps/partitions/oem_a.bin dumps/partitions/factory.bin
mkdir -p ~/mnt/sysa
sudo mount -o ro,noload,loop dumps/partitions/system_a.bin ~/mnt/sysa
ls ~/mnt/sysa
grep -hE "ro.build.(fingerprint|version.sdk|version.release)|ro.product.(device|model)|ro.debuggable|ro.adb.secure" ~/mnt/sysa/build.prop ~/mnt/sysa/system/build.prop 2>/dev/null
ls ~/mnt/sysa/priv-app ~/mnt/sysa/app ~/mnt/sysa/system/priv-app ~/mnt/sysa/system/app 2>/dev/null
ls ~/mnt/sysa | grep -i -E "webview" ; find ~/mnt/sysa -maxdepth 3 -iname "*webview*"
sudo umount ~/mnt/sysa
( cd dumps && sha256sum -c ../dumps.sha256 | grep -vc ': OK' )     # must print 0
```
Repeat (same pattern, `ro,noload`) for `factory.bin` (to see the factory props the repo says to edit for
`ro.debuggable=1`) and `oem_a.bin` (Android Things often keeps Google apps there). If `file` says "Android sparse
image" instead of ext4, tell me and use `simg2img` first. Outputs to record: build fingerprint, SDK level, HOME
package name, WebView present?, factory props contents. Also `avbtool info_image --image dumps/partitions/vbmeta_a.bin`
(AOSP avbtool, read-only) to see AVB flags and which partitions are verified (is `factory` covered?).

## Step 2 — Build the hello-world APK (NO device)
minSdk 27, targetSdk 27, one full-screen Activity with a big TextView; intent filters: MAIN/LAUNCHER, MAIN/HOME/DEFAULT,
and `android.intent.category.IOT_LAUNCHER`. Needs Android SDK cmdline-tools + JDK on the build machine (Dell or Mac;
this cloud session has no SDK). I can write the Gradle project into `apps/hello/` on request; build output stays
git-ignored (`*.apk` is not ignored yet — add before committing anything).

## Step 3 — Get ADB. Two options, decide after Step 1
> **Update after Step 1b (2026-09-30):** `ThingsAdbEnabler` (system priv-app) enables ADB only when it detects
> "AVB unlocked user build device" and blocks host ADB connections when locked; its strings show no `ro.debuggable`
> check. So Option B below is now UNLIKELY to give ADB by itself. See Option C.
### Option B — factory props (`ro.debuggable=1`), via BootROM, no AVB unlock  [try first if Step 1 shows it is viable]
- Change: edit a COPY of `factory.bin` (loop-mount rw on the copy, add the line), then `mtk w factory <modified.bin>`.
- Undo: `mtk w factory dumps/partitions/factory.bin` (BootROM works regardless of flash content).
- Unknowns: whether `factory` holds device-specific data beyond props (we have the dump); whether `ro.debuggable=1`
  actually enables ADB on a locked device (repo only says it enables a debug menu; USB.md says ADB is gated on AVB
  unlock) — so this may not work. Whether AVB covers `factory` (Step 1 `avbtool` check).
- Risk: low (single 32 MiB partition; restorable from two verified copies). `factory` is not on the rule-2 list but I
  would still name it explicitly in the yes.
### Option A — AVB unlock (what the repo documents)
- Needs `cube_unlock_credentials_v2.zip` (from the XDA thread, which this session cannot reach). Treat as secret key
  material: never commit (`.gitignore` already has `cube_unlock_credentials*` and `*.zip`).
- Commands: `python at_auth_unlock.py cube_unlock_credentials_v2.zip` in fastboot. **WARNING (read from the script): with no flags it ALSO clears the factory persistent digest (`stage` + `oem at-write-persistent-digest`). Use `--clear_factory_digest=false` unless we deliberately want that.** The script issues `fastboot oem ...`
  and `fastboot stage/get_staged` commands (from memory of AOSP's script: `oem at-get-vboot-unlock-challenge`,
  `get_staged`, `stage`, `oem at-unlock-vboot`). I could not fetch the script (googlesource is blocked). **Chris must
  read the script locally and I'll list its exact commands before any yes; each `fastboot oem` needs its own yes.**
- **Slots (from the XDA bundle's .bat files): unlocked device is meant to run slot A. Author's sequence = unlock, `fastboot set_active a`, `fastboot reboot`; relock = `fastboot oem at-lock-vboot!`, `fastboot set_active b`, `fastboot reboot`. Our clock currently runs slot B.**
- Change: persistent AVB lock state, possibly other ATX state; unlocks commonly wipe userdata (unverified here).
- Undo: `fastboot oem at-lock-vboot!` (the `!` is confirmed in the XDA first post); NOT proven to restore the prior state, and RPMB-held state is not in our
  backups. Userdata would be restorable from `dumps/partitions/userdata.bin` via BootROM.
- Before Option A: consider dumping RPMB (`mtk da rpmb r`: a `da` command, so it needs an explicit yes; read-only in effect)
  so the gap in our backup is at least partly closed.
- Expected outcome: ADB enabled but setup may never complete (per USB.md). That may be acceptable for testing an APK.
- Risk: medium. It is the only documented path, but the least reversible.
### Option C — pre-seed ADB in `userdata` offline (new, unverified)
- Idea: adbd on this build needs `Settings.Global.adb_enabled=1`, a trusted host key (`/data/misc/adb/adb_keys`) and
  `sys.usb.config` including adb. ThingsAdbEnabler normally does this only when unlocked. We could write those into a
  COPY of `userdata.bin` (mounted rw), then `mtk w userdata <modified.bin>` via BootROM, with no AVB unlock.
- Needed first (read-only, Step 1c): does `userdata.bin` contain `system/users/0/settings_global.xml`, `misc/adb/`,
  `property/`? Is /data encrypted (names look random)? What SELinux labels do those files carry (ls -Z)? Files we add
  must carry correct `security.selinux` xattrs or adbd may be denied.
- Unknowns: something else (framework, DeviceManagementService, a user restriction) may force adb_enabled back off;
  first boot may reset/wipe data. Writing ~5.3 GB takes roughly 13 min at the speeds we saw.
- Undo: `mtk w userdata dumps/partitions/userdata.bin` (verified dump + SanDisk copy). `userdata` is not on the rule-2
  list; clock currently holds no user data.
- Risk: low-medium; fully restorable, but a lot of moving parts.
Recommendation (revised): Step 1c, then decide between C and A.
Old recommendation: Step 1, then Option B if the props look right; fall back to Option A only with the RPMB dump done first.

## New blocker (2026-09-30): ADB over USB needs a modified cable
After the AVB unlock the clock boots (slot A, spinning Google colours) but the Dell never sees an ADB device. Repo USB.md: the port's OTG ID pin (8, purple) is pulled LOW internally = host mode; it must be pulled HIGH for peripheral mode. XDA snippet: a special cable with the OTG wire connected was needed. Exact wiring/voltage is not in the repo; the port is 1.8 V logic on pins 5/6, so do not tie pin 8 to 5 V without confirmation. Alternatives: serial root shell via `fastboot p2u on` (1.8 V UART adapter, pins 5/6/GND).

## Step 4 — Test sequence once `adb devices` lists the clock
R = read-only (no yes needed per rule 5). W = changes the device: explicit yes per exact command.
| # | Command | R/W | Undo |
|---|---------|-----|------|
| 1 | `adb devices` | R | |
| 2 | `adb shell getprop ro.build.fingerprint`, `ro.build.version.sdk`, `ro.product.device`; `cat /proc/meminfo \| head -3`; `df -h`; `pm list packages -f` | R | |
| 3 | `adb install hello.apk` | W (userdata) | `adb uninstall com.chris.hello` |
| 4 | `adb shell am start -n com.chris.hello/.MainActivity` | W (runtime only) | `am force-stop`; reboot |
| 5 | `adb shell cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME` | R | |
| 6 | `adb shell cmd package set-home-activity com.chris.hello/.MainActivity`, then reboot | W (settings) | `set-home-activity <original package/activity from #5>` |
| 7 | `adb shell pm disable-user --user 0 <google home pkg from Step 1/#5>` | W (system package, rule 1) | `pm enable <pkg>`; else restore `userdata.bin` via BootROM |
| 8 | `adb shell pm list packages \| grep -i webview` | R | |
| 9 | Internet from the app (needs Wi-Fi, see below) | W | |
Fill results in the LOG.md Phase 3 table.

Wi-Fi/OTA caution: connecting the clock to Wi-Fi may trigger an OTA update that changes firmware or AVB state
(my inference, unverified). Keep it offline until Step 1 shows how updates work; do #9 last and only with an explicit yes.

## Risks for Phase 3
| Risk | Likelihood | Mitigation |
|------|------------|------------|
| AVB unlock changes state we cannot back up (RPMB) | unknown | Prefer Option B; dump RPMB first if going A |
| Unlock wipes userdata | plausible | userdata dump exists; clock currently unconfigured |
| Disabling Google home leaves no launcher | medium | #7 only after #6; userdata restore via BootROM |
| OTA after Wi-Fi | unknown | stay offline until understood |
| ADB never appears on stock | medium-high | that itself answers the phase-3 question: stop and decide |

## Decisions needed from Chris
1. Run Step 1 (offline analysis) now? (no device, no writes)
2. Want me to write the `apps/hello/` Gradle project (Step 2)?
3. After Step 1: Option B first, or go straight to Option A?
