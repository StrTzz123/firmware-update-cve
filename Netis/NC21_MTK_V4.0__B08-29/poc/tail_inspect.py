#!/usr/bin/env python3
"""Inspect the bytes following the squashfs in the Netis NC21 firmware (read-only)."""
import sys, struct, zlib, re, json
fw = sys.argv[1]
data = open(fw, "rb").read()
sq_off = data.find(b"hsqs")
bytes_used = struct.unpack("<Q", data[sq_off + 40:sq_off + 48])[0]
end = sq_off + bytes_used
tail = data[end:]
print("file size=%d squashfs=[%d,%d) tail_len=%d" % (len(data), sq_off, end, len(tail)))
# runs of 0xFF vs. non-FF
runs = []
i = 0
while i < len(tail):
    j = i
    kind = "FF" if tail[i] == 0xFF else "DATA"
    while j < len(tail) and (("FF" if tail[j] == 0xFF else "DATA") == kind):
        j += 1
    runs.append((i, j, kind))
    i = j
print("runs (tail-relative offset, in file offset):")
for a, b, k in runs:
    print("  %-4s tail[%7d:%7d] file[0x%06x:0x%06x] len=%d" % (k, a, b, end + a, end + b, b - a))
for a, b, k in runs:
    if k != "DATA":
        continue
    chunk = tail[a:b]
    print("--- DATA run tail[%d:%d] file 0x%x len %d ---" % (a, b, end + a, len(chunk)))
    print("first 96 bytes hex:", chunk[:96].hex())
    print("last 96 bytes hex :", chunk[-96:].hex())
    txt = re.sub(rb"[^\x20-\x7e\n]", b".", chunk).decode("latin1")
    print("ascii preview (first 3000):")
    print(txt[:3000])
for magic in (b"deADC0DE", b"\xde\xad\xc0\xde"):
    for m in re.finditer(re.escape(magic), data):
        off = m.start()
        print("fwtool metadata magic %r at file offset %d (0x%x), tail offset %d" % (magic, off, off, off - end))
        hdr = data[off:off + 12]
        ln, crc, ver = struct.unpack(">III", data[off + 4:off + 16])
        print("  meta header: length=%d crc32=0x%08x version=%d" % (ln, crc, ver))
        body = data[off + 16:off + 16 + ln]
        print("  computed crc32(body)=0x%08x %s" % (zlib.crc32(body) & 0xFFFFFFFF, "OK" if (zlib.crc32(body) & 0xFFFFFFFF) == crc else "MISMATCH"))
        print("  body:", body[:2000].decode("latin1"))
