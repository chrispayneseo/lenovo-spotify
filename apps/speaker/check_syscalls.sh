#!/usr/bin/env bash
# Runs the patched librespot under qemu-arm with strace and fails if it makes any syscall that Android 8.1's app filter kills.
# No device access. Usage:  bash apps/speaker/check_syscalls.sh [path-to-librespot.stripped]
set -uo pipefail
W="${W:-$HOME/work/librespot-patched}"
BIN="${1:-$W/librespot.stripped}"
[ -x "$BIN" ] || { echo "ABORT: $BIN not found/executable"; exit 1; }
cd "$W"
echo "== syscall check under qemu (strace). Any listed name below would be killed by Android 8.1's filter."
FORBID='time64|statx|rseq|clone3|faccessat2|pidfd|close_range|openat2|epoll_pwait2|futex_waitv|mount_setattr|landlock|memfd_secret'
: > sys.all
run() { timeout 25 qemu-arm-static -strace "$@" 2>&1 | grep -aoE '^[0-9]+ +[a-z_0-9]+\(' | awk '{print $2}' | tr -d '(' >> sys.all || true; }
run "$BIN" --version
run "$BIN" --help
# exercise sockets, timers, epoll, threads: connect through a proxy port that refuses, with a throwaway cache dir
mkdir -p "$W/tmpcache"
run "$BIN" --backend pipe --disable-discovery --cache "$W/tmpcache" --name test --proxy http://127.0.0.1:9 --access-token dummy
# direct name resolution (what the dealer websocket does): musl reads the nameserver from $RESOLV_CONF
printf 'nameserver 1.1.1.1\n' > "$W/resolv.test"
RESOLV_CONF="$W/resolv.test" run "$BIN" --backend pipe --disable-discovery --cache "$W/tmpcache" --name test --access-token dummy
echo "-- did the resolver use RESOLV_CONF? (open of the test file, then sockets to 1.1.1.1):"
RESOLV_CONF="$W/resolv.test" timeout 25 qemu-arm-static -strace "$BIN" --backend pipe --disable-discovery --cache "$W/tmpcache" --name test --access-token dummy 2>&1 | grep -aE "resolv.test|1\.1\.1\.1|resolv.conf" | head -5 || true
sort sys.all | uniq -c | sort -rn > sys.summary
echo "syscalls seen (count name):"; cat sys.summary | head -60
if grep -qE "$FORBID" sys.summary; then
  echo; echo "FAIL: forbidden syscalls present:"; grep -E "$FORBID" sys.summary
  echo; echo "-- where do they come from? functions in the unstripped binary that load a blocked syscall number:"
  arm-linux-gnueabihf-objdump -d rsout/bin/librespot 2>/dev/null | awk '/^[0-9a-f]+ <.*>:$/{fn=$2} /#(397|403|407|413|414|422|439)[^0-9]/ && /mov/ {print fn, $0}' | head -25
  echo; echo "-- first strace lines around a forbidden call (qemu --version run):"
  timeout 25 qemu-arm-static -strace "$BIN" --version 2>&1 | grep -aE -B4 -A1 "$FORBID" | head -30
  exit 2
fi
echo "PASS: none of the known-blocked syscalls were made in these runs"

echo "(checked: $BIN  sha256 $(sha256sum "$BIN" | cut -d' ' -f1))"
