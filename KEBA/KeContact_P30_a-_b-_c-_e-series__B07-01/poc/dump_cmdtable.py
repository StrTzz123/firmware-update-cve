#!/usr/bin/env python3
"""Dump the KEBA P30 UDP service-console command table from the raw application image.

Usage: python3 dump_cmdtable.py <firmware.bin> [table_va=0x73768]

The image is a raw Cortex-M binary that is programmed at flash 0x10000, so
VA = file offset + 0x10000. The table is an array of 12-byte entries
{name_ptr, handler_ptr (thumb bit set), help_ptr} terminated by a zero entry.
"""
import struct, sys

BASE = 0x10000
path = sys.argv[1]
tab_va = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x73768
data = open(path, "rb").read()

def cstr(va):
    off = va - BASE
    if not (0 <= off < len(data)):
        return None
    end = data.find(b"\0", off)
    s = data[off:end]
    if len(s) > 80 or any(c < 32 or c > 126 for c in s):
        return None
    return s.decode()

print("idx  entry_va  name_va  name              fn_va   help_va  help")
n = 0
while True:
    off = tab_va - BASE + 12 * n
    if off + 12 > len(data):
        break
    name_va, fn, help_va = struct.unpack_from("<III", data, off)
    name = cstr(name_va)
    if (name is None or not (BASE <= fn < BASE + len(data))
            or not (BASE <= help_va < BASE + len(data))):
        print("stop at idx %d: name_va=0x%x fn=0x%x help_va=0x%x" % (n, name_va, fn, help_va))
        break
    print("%3d  0x%05x  0x%05x  %-16s  0x%05x  0x%05x  %s"
          % (n, tab_va + 12 * n, name_va, name, fn, help_va, cstr(help_va)))
    n += 1
print("entries:", n)
