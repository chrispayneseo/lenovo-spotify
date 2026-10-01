# apps/speaker — making the clock a Spotify Connect speaker

- `build_patched_librespot.sh` (run on the Dell): builds librespot 0.8.0 for 32-bit ARM against a patched musl (`patch_musl.py`) so it never issues syscalls Android 8.1's app seccomp filter kills (the stock build died with SIGSYS, exit 159, on `clock_gettime64`). Output `~/work/librespot-patched/librespot.stripped`. Verified: qemu strace shows only classic syscalls; on the clock `librespot --version` exits 0.
- One-off login (Dell, needs the binary above and qemu-user-static):
  `mkdir -p ~/work/librespot-cache && qemu-arm-static ~/work/librespot-patched/librespot.stripped --name Clock --backend pipe --disable-discovery --cache ~/work/librespot-cache --enable-oauth`
  Open the printed URL, approve, wait for "Authenticated", Ctrl+C. `~/work/librespot-cache/credentials.json` is a secret; never commit it.
- `python3 apps/clock/make_config.py --ssid ... --psk ...` then bakes it into the APK config.
