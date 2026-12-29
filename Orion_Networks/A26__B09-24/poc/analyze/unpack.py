#!/usr/bin/env python3
"""usage: analyze/unpack.py <zip> <outdir>  (stage 1)
B09-24 Orion A26: unpack zip -> nos.img / boot.rom -> uImage -> LZMA kernel -> gzip cpio rootfs -> nos.lzma.
stdlib only. usage: unpack.py <zip> <outdir>"""
import sys, zipfile, lzma, gzip, io, os, struct, hashlib, binascii
zp, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
z = zipfile.ZipFile(zp)
names = z.namelist()
print("ZIP entries:")
for i in z.infolist():
    print("  %10d  %s" % (i.file_size, i.filename))
z.extractall(out)
base = os.path.join(out, os.path.dirname(names[0]))
print("base:", base)

def find(prefixes, data, start=0):
    r = []
    for p in prefixes:
        i = data.find(p, start)
        while i != -1:
            r.append((i, p))
            i = data.find(p, i + 1)
    return sorted(r)

def cpio_list(data):
    """parse newc cpio; return list of (name, mode, size, dataoff) and end offset"""
    off = 0; items = []
    while off + 110 <= len(data):
        if data[off:off+6] != b'070701':
            break
        f = lambda i: int(data[off+6+i*8: off+6+i*8+8], 16)
        ino, mode, uid, gid, nlink, mtime, fsize, devmaj, devmin, rdevmaj, rdevmin, namesize, chk = [f(i) for i in range(13)]
        name = data[off+110: off+110+namesize-1].decode('latin1')
        hdr = off + 110 + namesize
        dstart = (hdr + 3) & ~3
        dend = (dstart + fsize + 3) & ~3
        if name == 'TRAILER!!!':
            return items, dend
        items.append((name, mode, fsize, dstart))
        off = dend
    return items, off

for n in sorted(os.listdir(base)):
    p = os.path.join(base, n)
    if os.path.isfile(p):
        d = open(p, 'rb').read()
        print("== %s size=%d md5=%s" % (n, len(d), hashlib.md5(d).hexdigest()))
        if n.endswith('.txt'):
            print(d[:3000].decode('latin1'))
        if n.endswith('_nos.img'):
            open(os.path.join(out, 'nos.img'), 'wb').write(d)
            print("nos.img head 0x0..0x140:")
            for o in range(0, 0x140, 16):
                print("  %04x: %s  %s" % (o, d[o:o+16].hex(' '), ''.join(chr(c) if 32 <= c < 127 else '.' for c in d[o:o+16])))
            print("  len=%d  len-0x210=%d" % (len(d), len(d)-0x210))
            a = struct.unpack('>I', d[0x0c:0x10])[0]; print("  [0x0c]=%d" % a)
            print("  [0x10]=%08x" % struct.unpack('>I', d[0x10:0x14])[0])
            body = d[0x210:]
            print("  crc32(0x210..end)      = %08x" % (binascii.crc32(body) & 0xffffffff))
            print("  crc32(0x00..end)       = %08x" % (binascii.crc32(d) & 0xffffffff))
            print("  crc32(0x14..end)       = %08x" % (binascii.crc32(d[0x14:]) & 0xffffffff))
            print("  crc32(0x14..0x210)     = %08x" % (binascii.crc32(d[0x14:0x210]) & 0xffffffff))
            print("  crc32(0x140..end)      = %08x" % (binascii.crc32(d[0x140:]) & 0xffffffff))
            print("  crc32(0x00..0x10)      = %08x" % (binascii.crc32(d[:0x10]) & 0xffffffff))
            magic, hc, ts, size, load, ep, dc, os_, arch, typ, comp = struct.unpack('>IIIIIIIBBBB', d[0x100:0x100+64-32])
            nm = d[0x100+32:0x100+64].rstrip(b'\0')
            print("  uImage: magic=%08x hcrc=%08x size=%d load=%08x ep=%08x dcrc=%08x os=%d arch=%d type=%d comp=%d name=%r" % (magic, hc, size, load, ep, dc, os_, arch, typ, comp, nm))
            print("  uImage hdr crc ok:", (binascii.crc32(d[0x104:0x140]) & 0xffffffff) == hc, " data crc ok:", (binascii.crc32(d[0x140:0x140+size]) & 0xffffffff) == dc)
            print("  d[0x140:0x210]:", d[0x140:0x210].hex())
            print("  d[0x200:0x220]:", d[0x200:0x220].hex())
        if n.endswith('boot.rom'):
            open(os.path.join(out, 'boot.rom'), 'wb').write(d)
            print("boot.rom head:")
            for o in range(0, 0x60, 16):
                print("  %04x: %s  %s" % (o, d[o:o+16].hex(' '), ''.join(chr(c) if 32 <= c < 127 else '.' for c in d[o:o+16])))
            for o in (0x400, 0x420, 0x430):
                print("  %04x: %s  %s" % (o, d[o:o+32].hex(' '), ''.join(chr(c) if 32 <= c < 127 else '.' for c in d[o:o+32])))
