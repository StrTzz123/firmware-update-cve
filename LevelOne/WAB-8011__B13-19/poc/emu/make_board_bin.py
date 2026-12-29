#!/usr/bin/env python3
"""64 KiB throwaway stand-in for the board-data partition: two locally administered MAC addresses at the
offsets the vendor S15maccheck/checkdev_agent scripts read from /dev/mtdblock5 (see emulation_evidence)."""
import sys
data = bytearray(65536)
data[:6] = bytes.fromhex("02 13 19 00 00 01")
data[0x5006:0x500c] = bytes.fromhex("02 13 19 00 00 02")
open(sys.argv[1], "wb").write(data)
