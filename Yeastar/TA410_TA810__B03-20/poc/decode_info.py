#!/usr/bin/env python3
"""Decode / encode the Yeastar TA410/TA810 `firmware_info` file (substitution cipher).

The two 65-character alphabets are string constants of the package-supplied updater `firmware_update`
(function firmware_info_read, firmware_update.c): plain alphabet at file offset 0x6980, code alphabet at
0x69c4 of the vendor ELF. A code character at index i of ALPHA_CODE stands for ALPHA_PLAIN[i].

usage: python3 -I decode_info.py decode|encode <firmware_info>
"""
import sys
from pathlib import Path

ALPHA_PLAIN = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789=.\n"
ALPHA_CODE = "234567819*xy+abcdefghijklmNOPQRSTUVWXYZstuvwFGHIJKLM@%^rzABCDE!n0"
assert len(set(ALPHA_PLAIN)) == len(ALPHA_PLAIN) == len(ALPHA_CODE) == len(set(ALPHA_CODE)) == 65

mode, path = sys.argv[1], sys.argv[2]
raw = Path(path).read_bytes().decode("latin1")
if mode == "decode":
    table = {c: ALPHA_PLAIN[i] for i, c in enumerate(ALPHA_CODE)}
elif mode == "encode":
    table = {c: ALPHA_CODE[i] for i, c in enumerate(ALPHA_PLAIN)}
else:
    raise SystemExit(__doc__)
sys.stdout.write("".join(table.get(c, c) for c in raw))
