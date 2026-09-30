#!/usr/bin/env python3
"""Compare dumped partition files against GPT lengths from `mtk printgpt` (read-only check).

Usage: python3 scripts/check_dump.py [dump_dir]   (default: dumps/partitions)
"""
import os
import sys

GPT = {  # name: length (hex), from mtk printgpt 2026-09-30
    "proinfo": 0x300000, "nvram": 0x500000, "misc": 0x100000, "kb": 0x200000,
    "dkb": 0x200000, "seccfg": 0x40000, "para": 0x80000, "frp": 0x100000,
    "metadata": 0x2000000, "logo": 0x800000, "lk_a": 0x60000, "lk_b": 0x60000,
    "tee_a": 0x500000, "tee_b": 0x500000, "boot_a": 0x2000000, "boot_b": 0x2000000,
    "system_a": 0x20000000, "system_b": 0x20000000, "vbmeta_a": 0x10000,
    "vbmeta_b": 0x10000, "vendor_a": 0x4000000, "vendor_b": 0x4000000,
    "oem_bootloader_a": 0x400000, "oem_bootloader_b": 0x400000,
    "factory": 0x2000000, "factory_bootloader": 0x1000000,
    "oem_a": 0x1f400000, "oem_b": 0x1f400000, "userdata": 0x13fe56e00,
}

d = sys.argv[1] if len(sys.argv) > 1 else "dumps/partitions"
if not os.path.isdir(d):
    sys.exit(f"no such directory: {d}")
files = {os.path.splitext(f)[0]: os.path.join(d, f) for f in os.listdir(d)}
bad = 0
for name, want in GPT.items():
    path = files.get(name)
    if path is None:
        print(f"MISSING   {name}")
        bad += 1
        continue
    got = os.path.getsize(path)
    if got != want:
        print(f"SIZE DIFF {name}: got {got:#x}, want {want:#x}")
        bad += 1
    else:
        print(f"ok        {name} ({got} bytes)")
extra = sorted(set(files) - set(GPT))
if extra:
    print("extra files:", ", ".join(extra))
print(f"\n{len(GPT) - bad}/{len(GPT)} partitions OK" + ("" if not bad else f", {bad} problem(s)"))
sys.exit(1 if bad else 0)
