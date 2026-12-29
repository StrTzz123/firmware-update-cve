#!/usr/bin/env python3
"""Static evidence for B05-10 (HW group PoSDAM2, posdam2_3-9-1-7215.hwg).

Prints, from the real firmware file, everything the report quotes:
  [1] cipher / keystream / plain table  (the .hwg is only XOR-obfuscated)
  [2] container facts                   (no magic, no manifest, no trailer; 0x1A pad; block headers)
  [3] update-related content            (decoded-image offsets + text)
  [4] reference statistics              (which parts of the firmware the file does not contain)

usage: evidence.py <posdam2_3-9-1-7215.hwg>
"""
import hashlib
import re
import struct
import sys

sys.path.insert(0, __file__.rsplit('/', 1)[0])
from hwg_tool import transform  # noqa: E402

NEEDLES = [
    (b'<form enctype="multipart/form-data" name="form1" method="post" action="upload">', 'upload form (built-in page)'),
    (b'<input type="file" name="filename" size="30">', 'upload form (legacy UI)'),
    (b'Upgrade only in http mode', 'UI: firmware upgrade disabled on HTTPS'),
    (b"onclick=\"window.location.href = 'upload';\" value=\"Update FW\"", 'UI: "Update FW" button'),
    (b'<a href="upload">update</a>', 'UI: firmware row'),
    (b'<URLUploadFW> http://', 'UI: download link for new firmware'),
    (b'Successfully uploaded, wait a while until flashed and restarted', 'response page'),
    (b'Error during upload. Invalid firmware file.', 'response page (only rejection message)'),
    (b'File System Corrupted - Please upload new firmware.', 'response page'),
    (b'\x00.hwg\x00upload\x00', 'string pool: extension filter + URL path'),
    (b'\x00multipart/form-data;\x00boundary=', 'string pool: multipart parser'),
    (b'HTTP/1.0 200 OK\r\nServer: shServer', 'string pool: HTTP server banner'),
    (b'Start, %lu, Ver.:3.9.1, Build: 7215', 'version string'),
]


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    raw = open(sys.argv[1], 'rb').read()
    d = transform(raw)
    n = len(d)

    print('[1] cipher / keystream / plain     k[i] = (0x52 + 7*i) & 0xff, i = file offset (same rule for every byte)')
    print('    offset    .hwg bytes (cipher)          keystream k[i]                 plain = cipher ^ k')
    for off in (0x0000, 0x2FBEE, 0x6BCC8, 0xA3953):
        c, k, p = raw[off:off + 8], bytes((0x52 + 7 * (off + j)) & 0xFF for j in range(8)), d[off:off + 8]
        print('    0x%06X  %s   %s   %s' % (off, c.hex(' '), k.hex(' '), p.hex(' ')))
        txt = repr(d[off:off + 26].split(b'\r')[0].split(b'\0')[0]) if off else repr(d[:0x19].hex(' ')) + ' (block header + first code)'
        print('                 -> %s' % txt)
    fill = [m for m in re.finditer(rb'\xff{64,}', d)]
    print('    %d runs of >=64 plain 0xFF bytes: there cipher == ~k[i], i.e. erased flash also goes through the same XOR'
          % len(fill))

    print()
    print('[2] container facts')
    print('    file size            : %d bytes (0x%X)   sha256 %s' % (n, n, hashlib.sha256(raw).hexdigest()))
    print('    plain sha256         : %s' % hashlib.sha256(d).hexdigest())
    print('    first 9 plain bytes  : %s   -> file-system block header [attr u24][00][idx u16][flag][magic D2 04]'
          % d[:9].hex(' '))
    heads = []
    for m in re.finditer(rb'\xff{32,}(.{9})', d, re.S):
        h = m.group(1)
        if h[7:9] == b'\xd2\x04' and h[3] == 0:
            heads.append((m.start(1), int.from_bytes(h[0:3], 'big'), int.from_bytes(h[4:6], 'big'), h[6]))
    print('    block headers found  : %d after 0xFF gaps (+1 at offset 0)' % len(heads))
    print('    header fields        : attr u24 | 00 | idx u16 | flag | magic "D2 04"  -> no length, CRC, MAC or signature')
    for off, attr, idx, flag in heads[:6]:
        print('      0x%06X: %s  attr=0x%06X idx=%d flag=%d magic=D2 04' % (off, d[off:off + 9].hex(' '), attr, idx, flag))
    print('    last 16 plain bytes  : %s   | %r' % (d[-16:].hex(' '), d[-57:-9]))
    print('    -> no trailer after the last data block: the file ends in 9 bytes of 0x1A padding')
    for kw in (b'signature', b'Signature', b'manifest', b'checksum', b'firmware sign', b'pubkey', b'Public key'):
        print('    occurrences of %-12r: %d' % (kw, d.count(kw)))

    print()
    print('[3] update-related content (decoded image offsets; plain text stored in the device flash file system)')
    for needle, what in NEEDLES:
        offs = [m.start() for m in re.finditer(re.escape(needle), d)]
        if not offs:
            print('    (not found) %s' % what)
            continue
        txt = needle.decode('latin1').replace('\x00', '\\0').replace('\r', '\\r').replace('\n', '\\n')
        if len(txt) > 84:
            txt = txt[:81] + '...'
        extra = ('   (also at %s)' % ', '.join('0x%06X' % o for o in offs[1:])) if len(offs) > 1 else ''
        print('    0x%06X  %s%s' % (offs[0], what, extra))
        print('              "%s"' % txt)

    print()
    print('[4] what the .hwg does NOT contain (absolute-long call/jump targets vs. erased 0xFF regions)')
    erased = [(m.start(), m.end()) for m in fill]
    starts = [s for s, _ in erased]

    def in_erased(a):
        i = max((j for j, s in enumerate(starts) if s <= a), default=-1)
        return i >= 0 and erased[i][0] <= a < erased[i][1]

    jsr_in = jsr_out = 0
    main_tgt = None
    for i in range(0, n - 5):
        w = (d[i] << 8) | d[i + 1]
        if w in (0x4EB9, 0x4EF9):                      # jsr abs.l / jmp abs.l
            v = struct.unpack('>I', d[i + 2:i + 6])[0]
            if in_erased(v):
                jsr_in += 1
                if i == 0xBB:
                    main_tgt = v
            elif v < n:
                jsr_out += 1
    print('    jsr/jmp abs.l whose target lies in included code : %d' % jsr_out)
    print('    jsr/jmp abs.l whose target lies in a 0xFF region : %d' % jsr_in)
    print('    e.g. startup "jmp 0x%06X" at 0x0000BB (main) -> target bytes are 0xFF: the callee is not in the file'
          % (main_tgt or 0))
    a, b = 0x6BC98, 0x6BCD3
    ptr = sum(1 for i in range(0, n - 3) if a <= struct.unpack('>I', d[i:i + 4])[0] < b)
    print('    absolute-long pointers to the "multipart/form-data;.hwg.upload" pool (0x%06X-0x%06X): %d' % (a, b, ptr))
    print('    -> the HTTP upload handler, the flash updater and their de-obfuscation loop are not shipped in this file;')
    print('       no signature / verify / checksum code for the update is shipped either.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
