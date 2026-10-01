#!/usr/bin/env bash
# Cross-builds librespot 0.8.0 (open-source Spotify Connect receiver) as a static 32-bit ARM binary for the clock
# (the clock's userland is 32-bit only). No device access. The binary is NOT committed (12 MB; build it when needed).
#   rustup target add armv7-unknown-linux-musleabihf ; sudo apt install gcc-arm-linux-gnueabihf
#   OUT=~/work/librespot bash apps/speaker/build_librespot.sh      -> $OUT/bin/librespot (+ stripped copy)
# Features: pipe/subprocess audio backends only (our app plays the PCM via AudioTrack), rustls with bundled web roots,
# no mDNS discovery (the device appears via the account's Connect state after login with cached credentials).
set -euo pipefail
OUT="${OUT:-$HOME/work/librespot}"
export CARGO_TARGET_ARMV7_UNKNOWN_LINUX_MUSLEABIHF_LINKER=arm-linux-gnueabihf-gcc CC_armv7_unknown_linux_musleabihf=arm-linux-gnueabihf-gcc
cargo install librespot --version 0.8.0 --locked --target armv7-unknown-linux-musleabihf \
  --no-default-features --features rustls-tls-webpki-roots --root "$OUT"
cp "$OUT/bin/librespot" "$OUT/librespot.stripped" && arm-linux-gnueabihf-strip "$OUT/librespot.stripped"
file "$OUT/librespot.stripped"; ls -l "$OUT/librespot.stripped"; sha256sum "$OUT/librespot.stripped"
