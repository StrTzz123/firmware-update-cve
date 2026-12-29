#!/usr/bin/env python3
"""Compare the emulated flash saved by a run_poc.sh trial with the vendor image.

    flash_diff.py <1.25.brn> <state.bin> [limit_hex]

The TCG plugin starts its 16 MiB flash array with 1.25.brn minus the 24-byte
header and saves it to state.bin when QEMU exits.  Only the firmware area is
reported (below `limit`, default 0xC00000); the running firmware rewrites its
own NVRAM files in 0xC00000-0xFFFFFF all the time.
"""
import struct
import sys
from pathlib import Path

brn = Path(sys.argv[1]).read_bytes()[24:].ljust(0x1000000, b"\xff")
new = Path(sys.argv[2]).read_bytes()
limit = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0xC00000
assert len(new) == 0x1000000, "state.bin must be 16 MiB"
changed = [i for i in range(0, limit, 0x1000) if brn[i:i + 0x1000] != new[i:i + 0x1000]]
print(f"firmware area 0x000000-0x{limit-1:X}: {len(changed)} sector(s) of 0x1000 differ from the vendor image")
for off in changed[:8]:
    print(f"  sector 0x{off:06X}")
    def show(buf):
        txt = "".join(chr(c) if 32 <= c < 127 else "." for c in buf[off:off+24])
        return f"{buf[off:off+24].hex(' ')}  |{txt}|"
    print(f"    vendor image : {show(brn)}")
    print(f"    after run    : {show(new)}")
    same = sum(1 for i in range(0x1000) if brn[off + i] == new[off + i])
    print(f"    bytes identical to the vendor image inside the sector: {same}/4096")
if len(changed) > 8:
    print(f"  ... {len(changed) - 8} more")
