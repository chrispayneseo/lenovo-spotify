# UPDATE-BLOCKING PLAN (DRAFT, 2026-09-30) — decide before the clock joins Wi-Fi

Why: firmware has A/B OTA enabled (`ro.build.ab_update=true`), an `update_engine` service, Google check-in apps
(CustomCheckin, PrebuiltGmsCoreThings, DeviceManagementService) and `ro.update.default_channel=gb-stable-channel`
(factory.prop). Inference (unverified): once online the clock may download an OTA into the inactive slot (B), try to boot
it, and our customised slot A (vbmeta_a flags=1, oem_a with our app) would not be the thing that boots if B succeeds;
XDA says an unlocked clock boots only slot A properly, so B would likely fail and fall back to A.

Options (decide after recon3):
A. **Disable update_engine in our firmware copy** (system_a: `system/etc/init/update_engine.rc`, add `disabled`; restore
   label u:object_r:system_file:s0 and mode 0644 root:root; e2fsck; write system_a, ~512 MB, explicit yes). One small file;
   GMS could still download a payload but cannot apply it. Undo: write original system_a.
B. **Block the update hosts on the router/DNS** (needs the hostnames recon3 finds; must not block Spotify, NTP or
   connectivity-check hosts). Router-dependent; fragile if hostnames change.
C. **Remove/rename the check-in apps** in system_a (CustomCheckin etc.). Riskier: other components may depend on them.
D. **Combination**: A now; B as belt-and-braces.
Recommendation pending recon3 output: A (smallest change, fully reversible), verified by the diagnostic app's PROPS
section (`init.svc.update_engine`) after boot.
