#!/usr/bin/env python3
"""B07-23: Android sparse image -> raw image (for read-only ext4 inspection with debugfs).

usage: sparse2raw.py <in.sparse> <out.raw>
"""
import struct, sys

src, dst = sys.argv[1], sys.argv[2]
f = open(src, "rb")
hdr = f.read(28)
magic, major, minor, fhs, chs, blk, total_blks, total_chunks, crc = struct.unpack("<IHHHHIIII", hdr)
assert magic == 0xED26FF3A, "not an Android sparse image"
print("sparse: major=%d minor=%d file_hdr=%d chunk_hdr=%d blk=%d blocks=%d (%d bytes) chunks=%d"
      % (major, minor, fhs, chs, blk, total_blks, total_blks * blk, total_chunks))
out = bytearray(total_blks * blk)
pos = 0
kinds = {0xCAC1: "RAW", 0xCAC2: "FILL", 0xCAC3: "DONTCARE", 0xCAC4: "CRC32"}
stats = {}
for i in range(total_chunks):
    t, res, csz, tsz = struct.unpack("<HHII", f.read(12))   # type, reserved, chunk_sz(blocks), total_sz
    kinds.setdefault(t, hex(t))
    stats[kinds[t]] = stats.get(kinds[t], 0) + 1
    data_len = tsz - 12
    if t == 0xCAC1:      # raw: data follows the header
        data = f.read(data_len)
        assert len(data) == csz * blk
        out[pos:pos + len(data)] = data
    elif t == 0xCAC2:    # fill
        f.read(data_len)
    elif t == 0xCAC3:    # don't care: already zero
        assert data_len == 0
    elif t == 0xCAC4:    # crc32 of expanded data
        f.read(4)
        continue
    else:
        sys.exit("unknown chunk type 0x%x" % t)
    pos += csz * blk
assert pos == total_blks * blk, (pos, total_blks * blk)
print("chunks:", stats)
open(dst, "wb").write(out)
print("wrote", dst, len(out), "bytes")
