#!/usr/bin/env python3
"""usage: analyze/unpack2.py <outdir>  (stage 2)
stage 2: nos.img -> lzma kernel -> gzip newc cpio -> rootfs ; nos.lzma -> nos.  usage: unpack2.py <unpackdir>"""
import sys, lzma, gzip, io, os, struct, hashlib, binascii
out = sys.argv[1]
img = open(os.path.join(out, 'nos.img'), 'rb').read()
# brute-force which zlib-crc32 window equals the stored header field at 0x10
want = struct.unpack('>I', img[0x10:0x14])[0]
print("stored [0x10]=%08x ; scanning zlib crc32 windows" % want)
hits = []
starts = list(range(0, 0x220)) + [0]
L = len(img)
for s in range(0, 0x220):
    for e in (L, L-4, L-1, L-0x100, L-0x140):
        if binascii.crc32(img[s:e]) & 0xffffffff == want:
            hits.append((s, e))
print("  zlib-crc32 window hits:", [("%#x" % s, "%#x" % e) for s, e in hits])
# windows with field zeroed
z = bytearray(img); z[0x10:0x14] = b'\0\0\0\0'
for s in range(0, 0x220):
    if binascii.crc32(bytes(z[s:])) & 0xffffffff == want:
        print("  hit with zeroed field: start %#x -> end" % s)
print("  zlib crc32 [4..end]   = %08x" % (binascii.crc32(img[4:]) & 0xffffffff))
print("  zlib crc32 [4..0x210] = %08x" % (binascii.crc32(img[4:0x210]) & 0xffffffff))
print("  crc32(0x08..end)      = %08x" % (binascii.crc32(img[8:]) & 0xffffffff))

k = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(img[0x140:])
print("kernel len", len(k))
open(os.path.join(out, 'kernel.bin'), 'wb').write(k)
ver = b'Linux version'
i = k.find(ver)
while i != -1 and i < len(k):
    print("  '%s' @ %#x: %s" % (ver.decode(), i, k[i:i+140].split(b'\0')[0].decode('latin1')))
    i = k.find(ver, i + 1)
    if i > 0x22b000: break
gz = [o for o in range(0x22b000-0x2000, 0x22b000+0x2000) if k[o:o+3] == b'\x1f\x8b\x08']
print("gzip magics near 0x22b000:", ["%#x" % o for o in gz])
o = 0x22b000
d = gzip.GzipFile(fileobj=io.BytesIO(k[o:]))
cp = d.read()
used = o + (d.fileobj.tell() if hasattr(d.fileobj, 'tell') else 0)
print("cpio len", len(cp), "sha256", hashlib.sha256(cp).hexdigest())
open(os.path.join(out, 'rootfs.cpio'), 'wb').write(cp)

def cpio_extract(data, dst):
    off = 0; n = 0; devskipped = 0
    os.makedirs(dst, exist_ok=True)
    while off + 110 <= len(data):
        assert data[off:off+6] == b'070701', "bad cpio magic at %#x" % off
        f = lambda i: int(data[off+6+i*8: off+6+i*8+8], 16)
        ino, mode, uid, gid, nlink, mtime, fsize, devmaj, devmin, rdevmaj, rdevmin, namesize, chk = [f(i) for i in range(13)]
        name = data[off+110: off+110+namesize-1].decode('latin1')
        dstart = (off + 110 + namesize + 3) & ~3
        dend = (dstart + fsize + 3) & ~3
        if name == 'TRAILER!!!':
            break
        ftype = mode & 0o170000
        path = os.path.join(dst, name)
        if name.startswith('dev/') or '..' in name.split('/') or name.startswith('/'):
            devskipped += 1
        else:
            if ftype == 0o040000:
                os.makedirs(path, exist_ok=True)
            elif ftype == 0o120000:
                tgt = data[dstart:dstart+fsize].decode('latin1')
                try:
                    if not os.path.lexists(path): os.symlink(tgt, path)
                except OSError as e: print("  symlink fail", name, e)
            elif ftype == 0o100000:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, 'wb').write(data[dstart:dstart+fsize])
                os.chmod(path, mode & 0o7777)
            else:
                devskipped += 1
        n += 1
        if fsize > 200000 or name.count('/') <= 1:
            print("  %06o %10d  %s" % (mode, fsize, name))
        off = dend
    print("entries:", n, "skipped(dev/special):", devskipped)
cpio_extract(cp, os.path.join(out, 'rootfs'))
nl = open(os.path.join(out, 'rootfs', 'nos.lzma'), 'rb').read()
nos = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(nl)
open(os.path.join(out, 'nos'), 'wb').write(nos)
print("nos len", len(nos), "sha256", hashlib.sha256(nos).hexdigest())
