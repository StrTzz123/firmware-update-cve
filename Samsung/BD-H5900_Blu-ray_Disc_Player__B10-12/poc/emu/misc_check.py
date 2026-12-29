#!/usr/bin/env python3
"""misc_check.py <original .RUF> <bdpprog>  -- crypto-related strings in the .RUF stages before the rootfs,
uImage CRC32 re-computation, and the branch island used by the digest comparison (static, read-only)."""
import re
import struct
import sys
import zlib

import capstone

r = open(sys.argv[1], "rb").read()
b = open(sys.argv[2], "rb").read()
print("crypto-related strings in the .RUF stages before the rootfs:")
for name, lo, hi in (("loader+U-Boot [0x0,0x68210)", 0, 0x68210), ("kernel zImage [0x68210,0x3C5BF0)", 0x68210, 0x3C5BF0)):
    seg = r[lo:hi]
    for pat in (r"rsa", r"ecdsa", r"sha(1|2|256|512)", r"x509|certificate", r"signature", r"hmac"):
        ms = list(re.finditer(pat.encode(), seg, re.I))
        ctx = sorted(set(seg[max(0, m.start() - 10):m.start() + 22].replace(b"\0", b"|").decode("latin1") for m in ms))[:3]
        print("  %-30s %-18s hits=%-3d %s" % (name, pat, len(ms), ctx))
print("uImage header @0x68210: hcrc stored 0x%08X recomputed 0x%08X | dcrc stored 0x%08X recomputed 0x%08X" % (
    struct.unpack_from(">I", r, 0x68214)[0], zlib.crc32(r[0x68210:0x68214] + b"\0\0\0\0" + r[0x68218:0x68240]) & 0xffffffff,
    struct.unpack_from(">I", r, 0x68228)[0], zlib.crc32(r[0x68250:0x68250 + 1531716]) & 0xffffffff))
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
i = next(md.disasm(b[0x3a4d84 - 0x8000:0x3a4d84 - 0x8000 + 4], 0x3a4d84))
print("digest comparison at 0x82CFC4 calls veneer 0x8ECDE8 -> 0x3A4D84 (%s %s; static libc string compare helper)" % (i.mnemonic, i.op_str))
