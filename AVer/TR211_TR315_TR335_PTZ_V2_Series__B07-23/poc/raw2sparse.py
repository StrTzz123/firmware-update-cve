#!/usr/bin/env python3
"""B07-23 PoC helper: raw ext4 image -> Android sparse image (what simg2img on the camera consumes).

usage: raw2sparse.py <in.raw> <out.sparse>
Non-zero block runs become RAW chunks, all-zero runs become DONTCARE chunks (block 0 always RAW).
"""
import struct, sys

src, dst = sys.argv[1], sys.argv[2]
d = open(src, "rb").read()
BLK = 4096
assert len(d) % BLK == 0
nb = len(d) // BLK
zero = bytes(BLK)
chunks = []            # (type, start_block, nblocks)
i = 0
while i < nb:
    z = d[i * BLK:(i + 1) * BLK] == zero
    j = i + 1
    if z:
        while j < nb and d[j * BLK:(j + 1) * BLK] == zero:
            j += 1
    else:
        while j < nb and d[j * BLK:(j + 1) * BLK] != zero:
            j += 1
    t = 0xCAC3 if z else 0xCAC1
    if i == 0:
        t = 0xCAC1
    chunks.append((t, i, j - i))
    i = j

out = bytearray(struct.pack("<IHHHHIIII", 0xED26FF3A, 1, 0, 28, 12, BLK, nb, len(chunks), 0))
nraw = ndc = 0
for t, s, n in chunks:
    if t == 0xCAC1:
        data = d[s * BLK:(s + n) * BLK]
        out += struct.pack("<HHII", t, 0, n, 12 + len(data)) + data
        nraw += 1
    else:
        out += struct.pack("<HHII", t, 0, n, 12)
        ndc += 1
open(dst, "wb").write(out)
print("raw2sparse: %d blocks, chunks raw=%d dontcare=%d, sparse bytes=%d (raw bytes=%d)"
      % (nb, nraw, ndc, len(out), len(d)))
