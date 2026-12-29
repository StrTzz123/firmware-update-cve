#!/usr/bin/env python3
"""64 KiB stand-in for the board-data partition (/dev/mtdblock5) that etc/init.d/maccheck.sh reads through
`macmanage get`: two locally administered MAC addresses at the offsets used by the vendor tool (same layout as
the B13-19 harness of the same vendor family)."""
import sys
data = bytearray(65536)
data[:6] = bytes.fromhex("02 13 19 00 00 01")
data[0x5006:0x500c] = bytes.fromhex("02 13 19 00 00 02")
open(sys.argv[1], "wb").write(data)
