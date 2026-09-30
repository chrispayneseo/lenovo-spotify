#!/usr/bin/env python3
"""Copy a vbmeta image and set the AVB header flags field (read-only on the input file).

  python3 scripts/patch_vbmeta_flags.py dumps/partitions/vbmeta_a.bin ~/work/stage/vbmeta_a.patched.bin 1

Flags: 1 = HASHTREE_DISABLED (no dm-verity), 2 = VERIFICATION_DISABLED, 3 = both.
AvbVBMetaImageHeader: magic 'AVB0' at 0; flags is a big-endian uint32 at byte offset 120.
The signature is NOT recomputed; this only makes sense while the bootloader is AVB-unlocked
(unlocked devices accept verification errors). Refuses to run unless magic is right and current flags == 0.
"""
import struct, sys, hashlib

OFFSET = 120

def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    src, dst, new = sys.argv[1], sys.argv[2], int(sys.argv[3])
    if new not in (1, 2, 3):
        sys.exit("flags must be 1, 2 or 3")
    data = bytearray(open(src, "rb").read())
    if data[:4] != b"AVB0":
        sys.exit("not a vbmeta image (magic != AVB0)")
    (cur,) = struct.unpack_from(">I", data, OFFSET)
    if cur != 0:
        sys.exit("current flags are %d, expected 0; refusing" % cur)
    struct.pack_into(">I", data, OFFSET, new)
    open(dst, "wb").write(data)
    print("input  sha256", hashlib.sha256(open(src, "rb").read()).hexdigest())
    print("output sha256", hashlib.sha256(bytes(data)).hexdigest())
    print("flags %d -> %d at offset %d; size %d bytes (unchanged)" % (cur, new, OFFSET, len(data)))

main()
