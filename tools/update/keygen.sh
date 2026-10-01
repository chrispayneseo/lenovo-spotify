#!/usr/bin/env bash
# One-time: create the update-signing key pair. The PRIVATE key never leaves this machine (and is never committed).
#   bash tools/update/keygen.sh
# Writes ~/work/clock-private/update_key.pem (private, chmod 600) and update_pub.der (public; bundled into the app by build.sh).
set -euo pipefail
D="${CLOCK_PRIVATE:-$HOME/work/clock-private}"
mkdir -p "$D"; chmod 700 "$D"
if [ -f "$D/update_key.pem" ]; then echo "key already exists: $D/update_key.pem (not overwriting)"; else
  ( umask 077; openssl genrsa -out "$D/update_key.pem" 3072 2>/dev/null )
  echo "created $D/update_key.pem (keep it private and back it up somewhere safe: losing it means future updates need a flash)"
fi
openssl rsa -in "$D/update_key.pem" -pubout -outform DER -out "$D/update_pub.der" 2>/dev/null
echo "public key: $D/update_pub.der  sha256 $(sha256sum "$D/update_pub.der" | cut -d' ' -f1)"
