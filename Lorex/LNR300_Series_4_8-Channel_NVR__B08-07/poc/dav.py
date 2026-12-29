#!/usr/bin/env python3
"""B08-07 digicap.dav container parser (XOR-obfuscated header, additive checksums).

Usage: dav.py <zip> <outdir>
Writes <outdir>/digicap.dav, <outdir>/header.bin (decoded 1076-byte header) and
extracts every table entry into <outdir>/files/<name>.  Prints the decoded header
fields and the file table with recomputed checksums.
"""
import struct, sys, zipfile, hashlib
from pathlib import Path

KEY = bytes.fromhex('bacdbcfed6caddd3bab9a3abbfcbb5be')
HDR_LEN = 0x434


def xor_decode(buf, base=0):
    """key index = (pos/16 + pos%16) % 16, pos relative to the start of the 1076-byte header."""
    out = bytearray(buf)
    for i in range(len(out)):
        pos = base + i
        out[i] ^= KEY[(pos // 16 + pos % 16) % 16]
    return bytes(out)


def parse(hdr):
    """Return the list of (name, size, stored_sum) descriptors that follow the 0x40-byte fixed part."""
    n = struct.unpack_from('<I', hdr, 0x0C)[0]
    out = []
    for i in range(n):
        name, size, csum = struct.unpack_from('<36sII', hdr, 0x40 + i * 0x2C)
        out.append((name.split(b'\0')[0].decode('latin1'), size, csum))
    return out


def main():
    zipp, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zipp) as z:
        for i in z.infolist():
            print('zip member: %-70s %8d' % (i.filename, i.file_size))
        dav = z.read('digicap.dav')
    (out / 'digicap.dav').write_bytes(dav)
    print('digicap.dav size %d sha256 %s' % (len(dav), hashlib.sha256(dav).hexdigest()))
    hdr = xor_decode(dav[:HDR_LEN])
    (out / 'header.bin').write_bytes(hdr)
    magic, hsum, hlen, nfiles = struct.unpack_from('<I4xIII', hdr, 0)
    print('magic=0x%08x (%r) header_check_sum=0x%x header_length=%d file_count=%d' % (magic, hdr[0:4], hsum, hlen, nfiles))
    print('byte-sum over header[0x0C,0x434) = 0x%x  (stored 0x%x)' % (sum(hdr[0x0C:hlen]), hsum))
    for off in range(0x10, 0x40, 4):
        v, = struct.unpack_from('<I', hdr, off)
        print('  hdr[0x%02x] = 0x%08x  %r' % (off, v, hdr[off:off + 4]))
    files = out / 'files'
    files.mkdir(exist_ok=True)
    pos = HDR_LEN
    ok = 0
    for name, size, csum in parse(hdr):
        data = dav[pos:pos + size]
        real = sum(data) & 0xFFFFFFFF
        st = 'OK' if real == csum else 'MISMATCH'
        ok += real == csum
        (files / name).write_bytes(data)
        print('%-24s off=%9d size=%9d stored_sum=0x%08x computed=0x%08x %s' % (name, pos, size, csum, real, st))
        pos += size
    print('table ends at %d, file size %d, checksums OK: %d/%d' % (pos, len(dav), ok, len(parse(hdr))))


if __name__ == '__main__':
    main()
