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


## Step A results (2026-09-30, from Chris's Dell) and revised plan
- vbmeta_a: signed SHA512_RSA4096 (pubkey sha1 d4d3109463151cc3b5c2bb50c7f70091142c5424), rollback index 1, **flags 0 (verity enabled)**.
  Descriptors: kernel cmdline with dm-verity for the SYSTEM root (`root=/dev/dm-0`, plus a flag-2 alternative `root=PARTUUID=$(ANDROID_SYSTEM_PARTUUID)` used when the hashtree is disabled);
  hash descriptors: boot, factory (empty digest, flags 1 = persistent digest), oem_bootloader; **hashtree descriptors: oem (515,936,256 B), system, vendor**.
- oem_a.bin has NO footer of its own (descriptor lives in vbmeta_a). system_a / vendor_a carry footers with unsigned hashtree descriptors.
- So a modified oem_a would fail dm-verity unless verity is disabled. Plan: set vbmeta_a header flags = 1 (HASHTREE_DISABLED) with scripts/patch_vbmeta_flags.py (signature not recomputed; relies on the AVB-unlocked bootloader accepting verification errors — UNTESTED on this clock).
- oem_a/app has 4 entries (mediashell, talkback, sparrow.oem, assistant.launcher), priv-app has com.google.assistant.core; all files labelled `u:object_r:oemfs:s0`.
- com.google.assistant.launcher (32.9 MB app.apk): intent filters include IOT_LAUNCHER, no HOME seen. com.android.iotlauncher (system_a) is the real HOME: priority -998 / -996.
- Hello APK: apps/hello (source), apps/hello/dist/hello.apk, built in the cloud (Ubuntu aapt/dx/apksigner, android-23.jar), signed with a throwaway debug key. Filters: LAUNCHER; HOME+DEFAULT priority 1000; IOT_LAUNCHER+DEFAULT priority 1000; minSdk/targetSdk 27, landscape, big clock.

### Revised write sequence (each write = its own explicit yes)
 W1: `mtk w vbmeta_a <patched vbmeta_a.bin, flags=1>` (64 KiB). Expect the clock to boot exactly as now (spinner). Undo: `mtk w vbmeta_a dumps/partitions/vbmeta_a.bin`.
 W2: `mtk w oem_a <oem_a with /app/com.chris.hello/app.apk added, label oemfs>`. Undo: `mtk w oem_a dumps/partitions/oem_a.bin`.
 Staging uses debugfs on a COPY (no loop-mount needed): mkdir, write, set ownership/mode, ea_set security.selinux, e2fsck -fn.
 Not yet known: whether a setup-wizard / not-provisioned state blocks HOME launching (possible follow-ups: settings in userdata, or disabling IoTSetupWizard in system_a — separate yes).
