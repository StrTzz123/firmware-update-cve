#!/usr/bin/env python3
"""B10-26: parse the (vendor, big-endian) RPM lead + signature/main headers of install.bin.

usage: rpm_headers.py <firmware.bin>
The Ruijie/Orion package uses the RPM on-disk layout but stores every integer big-endian
(the payload is for a MIPS-BE target). Tag numbers follow rpm <rpmtag.h>.
"""
import hashlib
import struct
import sys

TYPES = {0: 'NULL', 1: 'CHAR', 2: 'INT8', 3: 'INT16', 4: 'INT32', 5: 'INT64',
         6: 'STRING', 7: 'BIN', 8: 'STRING_ARRAY', 9: 'I18NSTRING'}
SIGTAGS = {62: 'HEADERSIGNATURES (region)', 63: 'HEADERIMMUTABLE (region end)',
           1000: 'SIGTAG_SIGSIZE', 1001: 'SIGTAG_ARCHIVESIZE', 1002: 'SIGTAG_PGP',
           1004: 'SIGTAG_MD5', 1005: 'SIGTAG_GPG', 1007: 'SIGTAG_PAYLOADSIZE',
           267: 'SIGTAG_DSAHEADER', 268: 'SIGTAG_RSAHEADER', 269: 'SIGTAG_SHA1HEADER',
           270: 'SIGTAG_LONGSIGSIZE', 271: 'SIGTAG_LONGARCHIVESIZE'}


def cstr(b, off):
    e = b.find(b'\0', off)
    return b[off:e if e >= 0 else None]


def main(path):
    d = open(path, 'rb').read()
    magic, major, minor, typ, archnum = struct.unpack_from('>IBBHH', d, 0)
    osnum, sigtype = struct.unpack_from('>HH', d, 76)
    name = d[10:38].split(b'\0')[0]
    print(f'file size            : {len(d)}')
    print(f'lead magic           : 0x{magic:08x} (bytes {d[0:4].hex()})  rpm v{major}.{minor}  '
          f'type={typ} arch={archnum} (4 = MIPS) os={osnum} sigtype={sigtype}')
    print(f'lead name            : {name.decode()}')
    off = 96
    for hname in ('signature header', 'main header'):
        hdr = d[off:off + 16]
        assert hdr[:4] == bytes.fromhex('8eade801'), hdr.hex()
        nindex, hsize = struct.unpack_from('>II', d, off + 8)
        base = off + 16
        data = base + 16 * nindex
        print(f'\n== {hname} @0x{off:x}: magic=8eade801 nindex={nindex} hsize={hsize} '
              f'(index @0x{base:x}, data @0x{data:x}, data end 0x{data + hsize:x})')
        for i in range(nindex):
            tag, typ_, o, cnt = struct.unpack_from('>iIII', d, base + 16 * i)
            nm = SIGTAGS.get(tag, '') if hname == 'signature header' else ''
            p = data + o
            if typ_ == 0:
                val = ''
            elif typ_ in (2, 3, 4, 5):
                fmt, sz = {2: '>B', 3: '>H', 4: '>i', 5: '>q'}[typ_], {2: 1, 3: 2, 4: 4, 5: 8}[typ_]
                vals = [struct.unpack_from(fmt, d, p + sz * k)[0] for k in range(cnt)]
                val = '[' + ', '.join(str(v) for v in vals[:12]) + (', ...' if cnt > 12 else '') + ']'
            elif typ_ == 6:
                val = repr(cstr(d, p)[:300].decode('latin1'))
            elif typ_ == 8:
                vals = []
                for k in range(cnt):
                    vals.append(cstr(d, p))
                    p += len(vals[-1]) + 1
                val = ' | '.join(repr(v.decode('latin1')) for v in vals)
                if len(val) > 700:
                    val = val[:700] + ' ...'
            elif typ_ == 7:
                val = f'<{cnt} bytes> ' + d[p:p + min(cnt, 48)].hex()
                if tag == 1004:
                    val += '   (binary digest)'
            else:
                val = f'type {typ_}'
            print(f'  [{i:2d}] tag={tag:5d} {nm:<30} type={TYPES.get(typ_, typ_):<12} '
                  f'off={o:5d} cnt={cnt:5d} @{p:#07x} {val}')
        if hname == 'signature header':
            tags_present = [struct.unpack_from('>i', d, base + 16 * i)[0] for i in range(nindex)]
            print(f'  signature tags present : {tags_present}')
            for t, nm_ in ((1002, 'PGP'), (1005, 'GPG'), (267, 'DSAHEADER'), (268, 'RSAHEADER')):
                print(f'  {nm_:<10} (tag {t}) present : {t in tags_present}   <- asymmetric signature')
            sig_data_end = data + hsize
            off = (sig_data_end + 7) & ~7
            main_off = off
        else:
            main_data_end = data + hsize
    print(f'\npayload (gzip) starts @0x{main_data_end:x}; payload bytes = {len(d) - main_data_end}')
    # Recompute the two keyless digests the way rpm does: SHA1 over the main header region,
    # MD5 over main header + payload.
    hdr_region = d[main_off:main_data_end - 16]          # up to (not incl.) the region trailer record
    print(f'SHA1(main header @0x{main_off:x}..0x{main_data_end - 16:x}) = '
          f'{hashlib.sha1(hdr_region).hexdigest()}   <-- compare tag 269')
    print(f'SHA1(whole main header incl. trailer) = {hashlib.sha1(d[main_off:main_data_end]).hexdigest()}')
    print(f'MD5 (main header + payload)          = '
          f'{hashlib.md5(d[main_off:]).hexdigest()}   <-- compare tag 1004')
    print(f'MD5 (payload only)                   = {hashlib.md5(d[main_data_end:]).hexdigest()}')


if __name__ == '__main__':
    main(sys.argv[1])
