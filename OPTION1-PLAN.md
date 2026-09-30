# OPTION 1 PLAN — custom home app via offline firmware edit (no ADB) — 2026-09-30

Status: PLAN. Step A is read-only recon. Every write to the clock needs Chris's explicit "yes" for that exact command
(CLAUDE.md rules 1 and 4). Rule 2: never write nvram, nvdata, persist, proinfo, protect1, protect2, seccfg, preloader, lk.
Why: ADB over USB needs a modified cable (OTG ID pin), which Chris declined. The clock is AVB-unlocked and boots slot A.

## Steps
A. Recon (read-only, on the Dell): (1) avbtool info_image on vbmeta_a / oem_a / system_a / vendor_a to see which partitions
   carry hash/hashtree descriptors and the vbmeta flags; (2) mount oem_a read-only: list app/ and priv-app/, SELinux xattrs
   of existing entries; (3) read the HOME intent filters (and priority) of com.google.assistant.launcher (oem_a) and
   IoTLauncher (system_a) with aapt.
B. Build hello-world APK (no device): minSdk/targetSdk 27, full-screen Activity, MAIN/LAUNCHER + MAIN/HOME/DEFAULT with
   high priority + IOT_LAUNCHER. Needs Android build-tools (aapt2, d8, apksigner) + android.jar API 27 + JDK.
C. Stage a modified oem_a OUTSIDE the repo: copy oem_a.bin, mount rw loop, add app/<pkg>/<pkg>.apk with root:root perms
   and the same SELinux label as sibling apps (setfattr), e2fsck -fn, unmount. Keep the stock launchers (higher-priority
   HOME intent filter should win; no deletion).
D. WRITE (needs yes): `mtk w oem_a <modified image>`. Undo: `mtk w oem_a dumps/partitions/oem_a.bin` (verified, plus SanDisk).
E. Power-cycle (both cables out) and watch the screen. Expected: hello screen. If not: check priority/ordering, consider
   (separate yes) renaming the Assistant launcher APK, or (separate yes) a vbmeta_a flags change (disable verity) if step A
   shows oem is hashtree-protected and boot fails.
F. Stop conditions: bootloop or unknown behaviour -> stop; restore oem_a (and vbmeta_a if touched) from dumps via BootROM.

## Unknowns
- Whether oem_a participates in dm-verity/hashtree and how the unlocked bootloader treats it (Step A avbtool).
- Whether HOME priority alone displaces the Assistant launcher, or a default-home setting in /data overrides it.
- Whether a debug-signed non-priv app in /oem/app gets the permissions it needs (hello world needs none).
- No logs without ADB: success judged only from the screen.
