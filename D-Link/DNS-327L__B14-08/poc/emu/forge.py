#!/usr/bin/env python3
"""forge.py - image tools for the D-Link DNS-327L firmware header (B14-08).

Header (0x80 bytes), all little-endian:
  +0x00..0x0f  4 x (off:u32, len:u32)   kernel / ramdisk / image.cfs / default.tar.gz
  +0x10..0x1f  4 x len (duplicated)
  +0x20..0x2f  4 x u32 "checksum"      = XOR of every 32-bit word of the segment (upload_firmware 0x11858)
  +0x30        magic 55 AA "DNS327L\\0" 55 AA
  +0x3c/3d/3e  product / custom / model id (0 / 8 / 13)
  +0x7c        offset of the extension table (entries of 0x60 bytes, chained by +0x5c)
Ext entry: dir[0x20] name[0x20] chmod:u16@0x40 exec:u8@0x42 off:u32@0x50 len:u32@0x54 xor:u32@0x58 next:u32@0x5c
"""
import struct, sys

def xorchk(buf, off, ln):
    v = 0
    for i in range(off, off + (ln & ~3), 4):
        v ^= struct.unpack_from('<I', buf, i)[0]
    return v & 0xffffffff

def fix(d):
    for i in range(4):
        off, ln = struct.unpack_from('<II', d, 8 * i)
        struct.pack_into('<I', d, 0x20 + 4 * i, xorchk(d, off, ln))
    # extension entries, too
    ext = struct.unpack_from('<I', d, 0x7c)[0]
    while ext:
        eoff, elen, ecs, nxt = struct.unpack_from('<IIII', d, ext + 0x50)
        struct.pack_into('<I', d, ext + 0x58, xorchk(d, eoff, elen))
        ext = nxt

def show(d):
    for i in range(4):
        off, ln = struct.unpack_from('<II', d, 8 * i)
        cs = struct.unpack_from('<I', d, 0x20 + 4 * i)[0]
        print('seg%d off=0x%08x len=0x%08x header=0x%08x computed=0x%08x %s' % (
            i + 1, off, ln, cs, xorchk(d, off, ln), 'MATCH' if cs == xorchk(d, off, ln) else 'MISMATCH'))
    ext = struct.unpack_from('<I', d, 0x7c)[0]
    while ext:
        e = d[ext:ext + 0x60]
        print('ext@0x%08x dir=%r name=%r chmod=%d exec=%d off=0x%08x len=0x%x xor=0x%08x computed=0x%08x next=0x%x' % (
            ext, e[:32].split(b'\0')[0], e[32:64].split(b'\0')[0], *struct.unpack_from('<H', e, 0x40), e[0x42],
            *struct.unpack_from('<III', e, 0x50), xorchk(d, *struct.unpack_from('<II', e, 0x50)),
            struct.unpack_from('<I', e, 0x5c)[0]))
        ext = struct.unpack_from('<I', e, 0x5c)[0]

def main():
    cmd = sys.argv[1]
    if cmd == 'show':
        show(open(sys.argv[2], 'rb').read()); return
    outp = sys.argv[3]
    src = bytearray(open(sys.argv[2], 'rb').read())
    if cmd == 'flip':                       # flip one byte, leave the checksums stale
        off = int(sys.argv[4], 0)
        src[off] ^= 0xff
        out = src
    elif cmd == 'fix':                      # recompute the 4 XOR "checksums"
        fix(src); out = src
    elif cmd == 'addext':                   # append one extension file that runs on install
        d, name, mode, exe, payload = sys.argv[4:9]
        blob = open(payload, 'rb').read()
        blob += b'\0' * (-len(blob) % 4)
        e = bytearray(0x60)
        e[0:len(d)] = d.encode(); e[32:32 + len(name)] = name.encode()
        struct.pack_into('<H', e, 0x40, int(mode))   # vendor runs: chmod %d
        e[0x42] = int(exe)
        foff = len(src) + 0x60
        struct.pack_into('<IIII', e, 0x50, foff, len(blob), 0, 0)
        old = struct.unpack_from('<I', src, 0x7c)[0]       # the vendor's own table (may be 0)
        struct.pack_into('<I', src, 0x7c, len(src))        # first entry = ours, chained to the old table
        struct.pack_into('<I', e, 0x5c, old)
        out = src + e + blob
        fix(out)
    else:
        sys.exit(__doc__)
    open(outp, 'wb').write(out)
    print('%s: wrote %s (%d bytes)' % (cmd, outp, len(out)))
    show(bytearray(out))

if __name__ == '__main__':
    main()
