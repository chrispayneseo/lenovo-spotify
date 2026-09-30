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
