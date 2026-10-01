#!/usr/bin/env bash
# Builds librespot 0.8.0 for the clock against a PATCHED musl (see patch_musl.py) so the binary makes no syscalls that
# Android 8.1's app seccomp filter kills (the stock static build died with SIGSYS on clock_gettime64).
# Run on the Dell (Ubuntu). No device access. Takes ~10 minutes.
#
# One-time prerequisites:
#   sudo apt install -y gcc-arm-linux-gnueabihf qemu-user-static make curl python3 cmake build-essential
#   curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh     (then open a new shell, or: source ~/.cargo/env)
#   rustup target add armv7-unknown-linux-musleabihf
# Run:  bash apps/speaker/build_patched_librespot.sh
# Result: ~/work/librespot-patched/librespot.stripped (used by apps/clock/build.sh and scripts/stage_clock.sh; not committed).
set -euo pipefail
cd "$(dirname "$0")/../.."
REPO=$PWD
W="${W:-$HOME/work/librespot-patched}"
MUSL_VER=1.2.4
MUSL_SHA=7a35eae33d5372a7c0da1188de798726f68825513b7ae3ebe97aaaa52114f039
die() { echo "ABORT: $*"; exit 1; }
for t in arm-linux-gnueabihf-gcc arm-linux-gnueabihf-ar arm-linux-gnueabihf-strip qemu-arm-static make curl python3 cargo rustup; do
  command -v "$t" >/dev/null || die "missing $t (see the prerequisites at the top of this script)"; done
rustup target list --installed | grep -q armv7-unknown-linux-musleabihf || die "run: rustup target add armv7-unknown-linux-musleabihf"
mkdir -p "$W"; cd "$W"

echo "== 1/4 musl $MUSL_VER, patched"
[ -f musl-$MUSL_VER.tar.gz ] || curl -fsSL -o musl-$MUSL_VER.tar.gz https://musl.libc.org/releases/musl-$MUSL_VER.tar.gz
echo "$MUSL_SHA  musl-$MUSL_VER.tar.gz" | sha256sum -c - || die "musl tarball hash mismatch"
rm -rf musl-$MUSL_VER out; tar xzf musl-$MUSL_VER.tar.gz
python3 "$REPO/apps/speaker/patch_musl.py" musl-$MUSL_VER
( cd musl-$MUSL_VER
  CC=arm-linux-gnueabihf-gcc AR=arm-linux-gnueabihf-ar RANLIB=arm-linux-gnueabihf-ranlib \
  CFLAGS="-march=armv7-a -mfpu=vfpv3-d16 -mfloat-abi=hard -mthumb -O2 -fno-stack-protector" \
  ./configure --target=arm --prefix="$W/out" --disable-shared >/dev/null
  make -j"$(nproc)" >make.log 2>&1 || { tail -20 make.log; die "musl build failed"; }
  make install >/dev/null )
M="$W/out/lib"; [ -f "$M/libc.a" ] || die "no patched libc.a"

echo "== 2/4 librespot 0.8.0 against the patched libc (linker wrapper; the Rust toolchain itself is not modified)"
RL="$(rustc --print sysroot)/lib/rustlib/armv7-unknown-linux-musleabihf/lib/self-contained"
cat > link-patched-musl.sh <<EOF
#!/bin/sh
# Link static ARM executables against the patched musl instead of the toolchain's bundled libc (libunwind.a still comes from the toolchain).
exec arm-linux-gnueabihf-gcc -static -nostartfiles -nostdlib -L$M $M/crt1.o $M/crti.o "\$@" -L$RL -Wl,--start-group -lc -lgcc -Wl,--end-group $M/crtn.o
EOF
chmod +x link-patched-musl.sh
export CARGO_TARGET_ARMV7_UNKNOWN_LINUX_MUSLEABIHF_LINKER="$W/link-patched-musl.sh"
export CARGO_TARGET_ARMV7_UNKNOWN_LINUX_MUSLEABIHF_RUSTFLAGS="-C link-self-contained=no"
# note: rustc's compiler-built-in libs and libunwind come from the toolchain; only libc.a and crt1/crti/crtn are replaced
export CC_armv7_unknown_linux_musleabihf=arm-linux-gnueabihf-gcc
rm -rf rsout
cargo install librespot --version 0.8.0 --locked --target armv7-unknown-linux-musleabihf \
  --no-default-features --features rustls-tls-webpki-roots --root "$W/rsout"
cp rsout/bin/librespot librespot.stripped && arm-linux-gnueabihf-strip librespot.stripped
file librespot.stripped

echo "== 3/4 syscall check under qemu (strace). Any listed name below would be killed by Android 8.1's filter."
FORBID='time64|statx|rseq|clone3|faccessat2|pidfd|close_range|openat2|epoll_pwait2|futex_waitv|mount_setattr|landlock|memfd_secret'
: > sys.all
run() { timeout 25 qemu-arm-static -strace "$@" 2>&1 | grep -aoE '^[0-9]+ +[a-z_0-9]+\(' | awk '{print $2}' | tr -d '(' >> sys.all || true; }
run ./librespot.stripped --version
run ./librespot.stripped --help
# exercise sockets, timers, epoll, threads: connect through a proxy port that refuses, with a throwaway cache dir
mkdir -p "$W/tmpcache"
run ./librespot.stripped --backend pipe --disable-discovery --cache "$W/tmpcache" --name test --proxy http://127.0.0.1:9 --access-token dummy
# direct name resolution (what the dealer websocket does): musl reads the nameserver from $RESOLV_CONF
printf 'nameserver 1.1.1.1\n' > "$W/resolv.test"
RESOLV_CONF="$W/resolv.test" run ./librespot.stripped --backend pipe --disable-discovery --cache "$W/tmpcache" --name test --access-token dummy
echo "-- did the resolver use RESOLV_CONF? (open of the test file, then sockets to 1.1.1.1):"
RESOLV_CONF="$W/resolv.test" timeout 25 qemu-arm-static -strace ./librespot.stripped --backend pipe --disable-discovery --cache "$W/tmpcache" --name test --access-token dummy 2>&1 | grep -aE "resolv.test|1\.1\.1\.1|resolv.conf" | head -5
sort sys.all | uniq -c | sort -rn > sys.summary
echo "syscalls seen (count name):"; cat sys.summary | head -60
if grep -qE "$FORBID" sys.summary; then
  echo; echo "FAIL: forbidden syscalls present:"; grep -E "$FORBID" sys.summary
  echo; echo "-- where do they come from? functions in the unstripped binary that load a blocked syscall number:"
  arm-linux-gnueabihf-objdump -d rsout/bin/librespot 2>/dev/null | awk '/^[0-9a-f]+ <.*>:$/{fn=$2} /#(397|403|407|413|414|422|439)[^0-9]/ && /mov/ {print fn, $0}' | head -25
  echo; echo "-- first strace lines around a forbidden call (qemu --version run):"
  timeout 25 qemu-arm-static -strace ./librespot.stripped --version 2>&1 | grep -aE -B4 -A1 "$FORBID" | head -30
  exit 2
fi
echo "PASS: none of the known-blocked syscalls were made in these runs"

echo "== 4/4 result"
sha256sum librespot.stripped
ls -l librespot.stripped
echo "Patched librespot: $W/librespot.stripped (apps/clock/build.sh and scripts/stage_clock.sh pick it up from there). Not committed to git."
