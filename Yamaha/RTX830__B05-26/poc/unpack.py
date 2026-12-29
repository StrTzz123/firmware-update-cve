# Read-only unpack of the Yamaha RTX830 distribution container (Python stdlib only).
# usage: python3 -I unpack.py <firmware> <outdir>
import sys, zlib, hashlib, struct
from pathlib import Path
src = Path(sys.argv[1]).read_bytes()
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
print('file size', len(src), hex(len(src)), 'sha256', hashlib.sha256(src).hexdigest())
hdr = src[:256]
u32 = lambda o: struct.unpack_from('<I', hdr, o)[0]
print('hdr u32 @0x00..0x20:', ' '.join('%08x' % u32(o) for o in range(0, 0x24, 4)))
print('hdr @0x18 u16:', struct.unpack_from('<HH', hdr, 0x18), ' @0x1c:', struct.unpack_from('<I', hdr, 0x1c)[0])
print('hdr @0x20 ascii:', hdr[0x20:0x30])
# locate every gzip member by magic and try zlib
off = 0
n = 0
while True:
    i = src.find(b'\x1f\x8b\x08', off)
    if i < 0:
        break
    d = zlib.decompressobj(31)
    try:
        dat = d.decompress(src[i:], 512 * 1024 * 1024)
        ok = d.eof
    except zlib.error as e:
        dat = b''; ok = False
    if ok:
        n += 1
        end = len(src) - len(d.unused_data)
        print('gzip#%d off=0x%x end=0x%x comp=%d decomp=%d sha256=%s gzip_crc32=%08x isize=%d' % (
            n, i, end, end - i, len(dat), hashlib.sha256(dat).hexdigest(),
            struct.unpack_from('<I', src, end - 8)[0], struct.unpack_from('<I', src, end - 4)[0]))
        (out / ('part%d.bin' % n)).write_bytes(dat)
        off = end
    else:
        off = i + 1
# raw region between member 2 and member 3 is the resource image area (see resources)
