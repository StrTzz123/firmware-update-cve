# Build a tampered RTX830 firmware container: patch one string inside the main exec image (part1),
# re-deflate it with plain zlib, keep every other byte of the vendor file, fix only the self-describing
# size field the loader consumes (header u32 @0x0c = offset of the embedded loader header).
# usage: python3 -I forge.py <orig.container> <part1.bin> <out.container>
import sys, zlib, struct, hashlib, time
from pathlib import Path
orig = Path(sys.argv[1]).read_bytes()
part1 = bytearray(Path(sys.argv[2]).read_bytes())
old = b'Tue Jul 15 12:21:51 2025'
new = b'Tampered-Image-B05-26'
occ = [i for i in range(len(part1)) if part1[i:i + len(old)] == old] if len(part1) < 0 else []
occ = []
i = part1.find(old)
while i >= 0:
    occ.append(i); i = part1.find(old, i + 1)
print('occurrences of build string in part1:', [hex(x) for x in occ])
assert occ and len(new) <= len(old)
for i in occ:
    part1[i:i + len(old)] = new + b'\0' * (len(old) - len(new))
part1 = bytes(part1)
assert len(part1) == 86921664
t = time.time()
c = zlib.compressobj(6, zlib.DEFLATED, -15)
body = c.compress(part1) + c.flush()
print('deflate seconds %.1f' % (time.time() - t))
g1_start, g1_end, p3_hdr = 0x100, 0x6f089d, 0x81eebc
# original gzip member header (up to the deflate stream)
flg = orig[g1_start + 3]
h = g1_start + 10
if flg & 4:
    xlen = struct.unpack_from('<H', orig, h)[0]; h += 2 + xlen
for bit in (8, 16):
    if flg & bit:
        h = orig.index(b'\0', h) + 1
if flg & 2: h += 2
print('gzip#1 FLG=%#x header bytes=%d mtime=%s' % (flg, h - g1_start, struct.unpack_from('<I', orig, g1_start + 4)[0]))
gz1 = orig[g1_start:h] + body + struct.pack('<II', zlib.crc32(part1) & 0xffffffff, len(part1) & 0xffffffff)
hdr = bytearray(orig[:0x100])
struct.pack_into('<I', hdr, 0x0c, 0x100 + len(gz1) + (p3_hdr - g1_end))
out = bytes(hdr) + gz1 + orig[g1_end:]
Path(sys.argv[3]).write_bytes(out)
print('orig size %d  tampered size %d' % (len(orig), len(out)))
print('header @0x0c: orig %#x -> tampered %#x' % (struct.unpack_from('<I', orig, 0xc)[0], struct.unpack_from('<I', out, 0xc)[0]))
d = zlib.decompressobj(31); dec = d.decompress(out[0x100:], 512 * 1024 * 1024); assert d.eof
print('tampered gzip#1 inflates to %d bytes; sha256(part1) orig %s tampered %s' % (
    len(dec), hashlib.sha256(Path(sys.argv[2]).read_bytes()).hexdigest()[:16], hashlib.sha256(dec).hexdigest()[:16]))
print('tampered banner string at part1+0x%x: %r' % (occ[0], dec[occ[0]:occ[0] + 40].split(b'\0')[0]))
tail_o, tail_t = orig[g1_end:], out[0x100 + len(gz1):]
print('tail (gzip#2 + resources + loader + trailer) byte-identical:', tail_o == tail_t, len(tail_t))
print('header bytes differing:', [hex(i) for i in range(0x100) if hdr[i] != orig[i]])
print('sha256 tampered container:', hashlib.sha256(out).hexdigest())
