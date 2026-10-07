# RESTORE.md — unbrick / restore procedure

**Status (2026-09-30): single-partition restore PROVEN.** `mtk w logo dumps/partitions/logo.bin` wrote OK, the read-back sha256 was identical, and the clock booted normally afterwards.
**Still untested:** writing boot1/boot2/preloader, lk, seccfg or other protected partitions, `mtk wl`, and the SP Flash Tool fallback. RPMB was not dumped.

Every command here WRITES to the device and, per CLAUDE.md rule 1, needs Chris's explicit "yes" for that exact command.
Rule 2: never write `nvram`, `nvdata`, `persist`, `proinfo`, `protect1`, `protect2`, `seccfg`, `preloader` or `lk`
unless Chris asks for that partition by name.

## Backups (verified 2026-09-30)
- Dell: `~/lenovo-spotify/dumps/` + `dumps.sha256` (35 files, sha256 verified).
- SanDisk USB (Mint live stick, ext4 `writable` partition): `/media/chris/writable/lenovo-clock-backup-2026-09-30/` (copy verified, 0 failures).
- Contents: `dumps/partitions/` = all 29 GPT partitions + `gpt`, `gpt_backup`, `hwparam`; `dumps/boot1_preloader.bin`, `dumps/boot2.bin` (eMMC boot areas, 4 MiB each). RPMB NOT dumped.
- Verify before restoring: `( cd dumps && sha256sum -c ../dumps.sha256 )` must show 0 failures.

## Why the clock should be recoverable
The MediaTek BootROM is in the SoC, not in flash, so BROM + Kamakiri worked with stock flash and should still work if flash content is damaged. Each mtkclient run needs a fresh connect; nothing in flash is needed to reach BROM.

## Enter BootROM (Linux host, as used so far)
1. `source tools/mtkclient/venv/bin/activate`; `sudo systemctl stop ModemManager`.
2. Unplug clock power only (A-to-A cable stays connected).
3. Start the mtk command FIRST; it prints "Waiting for PreLoader VCOM".
4. Hold Volume +, plug clock power in while holding, hold until mtkclient responds.
If it says "Please disconnect, start mtkclient and reconnect": unplug power and redo from step 2.

## Commands (mtkclient syntax per its README-USAGE; write forms are UNTESTED here)
- One partition: `mtk w <partition> dumps/partitions/<partition>.bin`
- Test restore (Phase 2 gate): `mtk w logo dumps/partitions/logo.bin` (identical bytes; see LOG.md).
- boot1 (preloader): `mtk w preloader dumps/boot1_preloader.bin --parttype boot1` (only on explicit request, rule 2).
- boot2: `mtk w preloader dumps/boot2.bin --parttype boot2` (same caution).
- All partitions from a folder: `mtk wl dumps/partitions` — NOT recommended for a partial fix; it writes everything including protected partitions.
- Full flash image: not available (we dumped per partition, not `rf`).
After any write: re-read the same partition to a temp file and compare sha256 against the dump file.

## If the clock does not boot after a change
1. Enter BootROM as above and write back the affected partition(s) from `dumps/partitions/`.
2. Restore A/B pairs together if unsure (e.g. `boot_a`+`boot_b`, `vbmeta_a`+`vbmeta_b`).
3. Only as a last resort, and only with explicit instruction, restore `preloader` (boot1/boot2), `lk_a`/`lk_b`, `seccfg`.
4. If BootROM is unreachable, stop and report; fallback is SP Flash Tool (repo: untocodes/lenovo-cube-hacking, `spflash/`), which has not been tried.


## Current modified state of the clock (2026-09-30, after Phase 3) and how to return to stock
What differs from stock now:
1. **AVB unlocked** (`fastboot oem at-unlock-vboot`, credentials from the XDA bundle; factory persistent digest NOT cleared).
2. **Active slot = a** (stock was b).
3. **vbmeta_a patched**: header flags 0 -> 1 (HASHTREE_DISABLED); signature no longer valid. Patched sha256 7446f2803f0834a801bbe954a9d406d8c5f923a688c26cb33b7f26eaf497e5a6.
4. **oem_a modified**: adds /app/com.chris.hello/app.apk (hello app, HOME filter). Modified sha256 edd71d4bc802697beada06c833634b3aa68aae0c3d1e01e067653ccdfee92f3d.
5. **system_a modified (2026-10-01)**: `/system/etc/init/update_engine.rc` has an added `    disabled` line (update_engine never starts). Modified sha256 2663b1a30b2d02fb3e99f4eae2863c365e13f3db03cf874215137d0aadee753b.
6. **oem_a now holds the v6.3 Clock Display app + librespot speaker** (com.chris.hello 6.3-speaker, image sha256 768c17e288ba2b8fe74deaa3bf9292fa81f248d9cc72c3fecceebaf3fe43fc4e; contains Wi-Fi, Spotify and librespot credentials, so the staged image stays on the Dell; it also carries /oem/app/com.chris.hello/librespot). Earlier images: v4 ffa26756…cb1e (no speaker), v3c 627fde85…ed2e, v2 diag 49e4d481…e555, v1 hello edd71d4b…2f3d.
7. **userdata changed at runtime**: Android stored "Hello Clock = default home" (and whatever first-boot-after-unlock did). Our userdata.bin dump predates all of this.
Return to stock (each command WRITES and needs Chris's explicit yes; BootROM entry: start mtk first, then Vol+ while adding power):
  a. `mtk w oem_a dumps/partitions/oem_a.bin`   (sha256 b75e38d8...16e73)
  a2. `mtk w system_a dumps/partitions/system_a.bin`   (sha256 33b3c5b4...ccdc; restores update_engine; 512 MiB, a few minutes)
  b. `mtk w vbmeta_a dumps/partitions/vbmeta_a.bin`   (sha256 a0e8c2ab...7ce06)
  c. in fastboot: `fastboot oem at-lock-vboot!`, then `fastboot set_active b`, then `fastboot reboot`
  d. if the stock UI misbehaves because of stale settings: `mtk w userdata dumps/partitions/userdata.bin` (~5.3 GB, roughly 13-25 min).
Verify each write by reading back and comparing sha256. RPMB was dumped (dumps/rpmb.bin) but is NOT restorable without its keys; relock does not provably restore RPMB-held state.
Partial undo (just drop the app): only step a. Stale default-home preference is cleared by Android when the package is gone.
7. **system_a modified again (2026-10-01, self-update)**: adds /system/priv-app/ClockDisplay/ClockDisplay.apk (v10, with config) and /system/etc/permissions/privapp-permissions-clockdisplay.xml; update_engine still disabled. Image sha256 4a89378adf80845ca84675386da07cf43d24aba0ee4958ad50b357b959669324. Undo to the state before it: `mtk w system_a ~/work/stage_sys/system_a.noupdate.bin` (2663b1a3…753b); to stock: `mtk w system_a dumps/partitions/system_a.bin`. After self-updates the running app lives in /data/app (userdata) as an update of the system app; the system copy stays v10. Rolling back an update by hand: uninstall the update (the app does it automatically after 4 unhealthy starts) or restore userdata; an older system image alone does not remove a newer /data update.
8. **system_a, two-package design (staged 2026-10-01, NOT yet written when this was added)**: `scripts/stage_system_two.sh` builds `~/work/stage_two/system_a.two.bin` from `system_a.noupdate.bin` (2663b1a3…753b): adds /system/app/ClockDisplay (clock app v18, with config, plus lib/arm/*.so), /system/priv-app/ClockUpdater (updater v1) and /system/etc/permissions/privapp-permissions-clockupdater.xml; no priv-app ClockDisplay any more. Undo: `mtk w system_a ~/work/stage_sys/system_a.noupdate.bin` (2663b1a3…753b), or to stock `mtk w system_a dumps/partitions/system_a.bin`. If the clock bootloops after it, restore the 2663b1a3 image first. A /data update of com.chris.hello (v17 now) stays in userdata unless the system copy's versionCode is higher (v18 > v17 here, so Android should revert to the system copy at first boot); to drop an update by hand uninstall it or restore userdata.
9. **Current state (2026-10-07, after the maintenance flash):** system_a = two-package image sha256 b691f10f03d88d50a8abfbc67993429bd1d801a271b755533760c0dc2d95f4a0 (clock app in /system/app, privileged updater, ADB over Wi-Fi); oem_a = stock minus mediashell sha256 330559913f3c34de82d1a40ad3fffa4d04441a034a6604125e420f0f647e2f1d; userdata = Phase 2 original restored, then normal use (app updates live in /data and are removed by the installer's rollback or by an update with a higher versionCode). Undo to the previous state: `mtk w system_a ~/work/now/system_a.bin` (v16 priv image c55be5d5…), `mtk w oem_a ~/work/now/oem_a.bin` (v6.3 768c17e2…); to stock: `mtk w system_a dumps/partitions/system_a.bin`, `mtk w oem_a dumps/partitions/oem_a.bin`, `mtk w userdata dumps/partitions/userdata.bin`, then fastboot relock/slot steps in item 7 above.
10. **system_a + clock-slot.rc and slot A active (2026-10-07):** system_a = b691f10f… plus /system/etc/init/clock-slot.rc, sha256 5850a50f9617f2fbc8857e596a98b796ae78af85b3e5e08d9d7b29403bd2fadf (~/work/stage_slot/system_a.slot.bin); oem_a = fe646008a62bec8640ba6e12b3f2024a2a4709efcfb98d365883fbf9461b7afd (~/work/stage_oem2/oem_a.trim.bin: no mediashell/assistant.core/assistant.launcher); `fastboot set_active a` done, slot A successful. Undo: `mtk w system_a ~/work/stage_two/system_a.two.bin` (b691f10f…, no slot rule: slot A will fall back to B after a few boots), `mtk w oem_a ~/work/stage_oem/oem_a.trim.bin` (33055991…2f1d); `fastboot set_active b` returns to the stock slot.

11. **system_a with updater v2 (2026-10-07):** system_a = 5850a50f… with /system/priv-app/ClockUpdater/ClockUpdater.apk replaced by updater v2 (requests com.chris.updater.CONTROL), sha256 a153a99aebb2e3353def379837fa1f3169d26b4d43657cde46bf4c0c6be6ca13 (~/work/stage_updfix/system_a.updfix.bin). Undo: `mtk w system_a ~/work/stage_slot/system_a.slot.bin` (5850a50f…, updater v1). Note: slot A is marked successful, so a system_a that fails to boot does not fall back to slot B by itself; restore over BootROM.
