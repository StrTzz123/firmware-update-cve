#!/usr/bin/env python3
"""List the members of a (vendor or forged) .swu with the container check field and what
the bytes of each member actually sum to (stdlib only)."""
import sys
import zlib

for path in sys.argv[1:]:
    print('==', path.rsplit('/', 1)[-1])
    with open(path, 'rb') as f:
        while True:
            h = f.read(110)
            if len(h) < 110 or h[:6] not in (b'070701', b'070702'):
                print('   end of archive at offset', f.tell() - len(h))
                break
            fld = [h[6 + 8 * i:14 + 8 * i] for i in range(13)]
            namesize = int(fld[11], 16)
            size = int(fld[6], 16)
            name = f.read(namesize - 1).decode()
            f.read(1 + (-(110 + namesize)) % 4)
            stored = int(fld[12], 16) if h[:6] == b'070702' else None
            data = f.read(size)
            f.read((-size) % 4)
            if name == 'TRAILER!!!':
                break
            s = sum(data) & 0xffffffff
            print('   %-30s %9d B  magic %s  check field %s  sum of bytes 0x%x  (low 16 bits 0x%04x)  crc32 0x%08x'
                  % (name, size, h[:6].decode(), '0x%x' % stored if stored is not None else 'none',
                     s, s & 0xffff, zlib.crc32(data)))
