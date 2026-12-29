#!/usr/bin/env python3
"""B13-29: render the static-evidence screenshots from the real firmware files.

usage: shots_static.py <report_dir> <_work dir>
  <_work>/rootfs            extracted vendor rootfs (unsquashfs -o 1440866 of the .bin)
  <_work>/checkupfile.asm   capstone listing produced by disasm.py (address: word mnemonic)
Outputs image/1.png and image/2.png (+ the exact text that was rendered, as image/*.txt source in _work).
"""
import re, subprocess, sys
from pathlib import Path

rd, work = Path(sys.argv[1]), Path(sys.argv[2])
img = rd / 'image'
img.mkdir(exist_ok=True)
shot = str(rd.parents[1].parent / 'tools/shot/shot.py')


def disasm(path, start, end):
    """Capstone listing of a stripped, non-PIE MIPS BE binary (vaddr = file offset + 0x400000)."""
    from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN
    d = open(path, 'rb').read()
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_BIG_ENDIAN)
    out, pc = [], start
    while pc < end:
        got = False
        for i in md.disasm(d[pc:end], 0x400000 + pc, count=1):
            out.append('%08x:  %08x  %-8s %s' % (i.address, int.from_bytes(d[pc:pc + 4], 'big'), i.mnemonic, i.op_str))
            pc += i.size
            got = True
        if not got:
            out.append('%08x:  %08x  .word' % (0x400000 + pc, int.from_bytes(d[pc:pc + 4], 'big')))
            pc += 4
    return out


binf = work / 'rootfs/bin/checkupfile'
raw = binf.read_bytes()
asm = disasm(binf, 0x900, 0x2540)


def rng(lo, hi):
    return [l for l in asm if lo <= int(l[:8], 16) <= hi]


def ann(l):
    if not re.match(r'[0-9a-f]{8}:', l):
        return ''
    a = int(l[:8], 16)
    m = re.search(r'addiu    \$a1, \$v0, 0x([0-9a-f]+)', l)
    if m:
        off = int(m.group(1), 16)
        return 'memcmp(hdr, "%s", 4)' % raw[off:off + 4].decode('latin1')
    return {0x401f9c: 'chk = fw_checksum16(hdr + 0x10, len)   /* kernel/rootfs blocks */',
            0x402074: 'chk = byte_checksum(hdr + 0x10, len)   /* other blocks */',
            0x4020c4: 'fwrite("CheckSUM error")'}.get(a, '')


code1 = ['; bin/checkupfile (MIPS32 BE, non-PIE: file offset = vaddr - 0x400000), capstone listing',
         '; offsets 0x400b10 / 0x400ba0: sum of all payload bytes / big-endian 16-bit words == 0',
         ''] + rng(0x401b54, 0x401bf0) + \
        ['; ... same memcmp chain for "w6bg" (0x401c10) and "r6cr" (0x401c58), then for every block:'] + \
        rng(0x402058, 0x402084) + rng(0x4020c0, 0x4020dc)
text1 = '\n'.join((l.ljust(42) + '; ' + ann(l)) if ann(l) else l for l in code1) + '\n'
(work / 'shot1_src.txt').write_text(text1)
hl1 = []
for l in code1:
    a = int(l[:8], 16) if re.match(r'[0-9a-f]{8}:', l) else -1
    if 0x401b8c <= a <= 0x401ba4 or 0x40206c <= a <= 0x402080 or 0x4020c0 <= a <= 0x4020dc:
        hl1.append(code1.index(l) + 1)

# image 2: the magic -> partition table and the erase/write strings of bin/update_main (real strings output)
up = work / 'rootfs/bin/update_main'
s2 = subprocess.run(['strings', '-a', '-n', '4', '-t', 'x', str(up)], capture_output=True, text=True).stdout.splitlines()
keep = [l for l in s2 if 0x3ddf <= int(l.split()[0], 16) <= 0x3fac or 0x4018 <= int(l.split()[0], 16) <= 0x4024
        or 0x40c0 <= int(l.split()[0], 16) <= 0x40ec or 0x4524 <= int(l.split()[0], 16) <= 0x45b4
        or 0x45d4 <= int(l.split()[0], 16) <= 0x4608 or 0x4618 <= int(l.split()[0], 16) <= 0x462c
        or 0x47bc <= int(l.split()[0], 16) <= 0x47bc or 0x4284 <= int(l.split()[0], 16) <= 0x4284]
text2 = '$ strings -a -n 4 -t x bin/update_main | awk <offset filter>\n' + '\n'.join(keep) + '\n'
(work / 'shot2_src.txt').write_text(text2)
hl2 = [i + 2 for i, l in enumerate(keep) if re.search(r' cs6c$| cr6c$| r6cr$|Total Image \(no check\)|Performing Flash Erase|write %ld to flash|wrote success|/dev/mtdc2$|/dev/mtdc1$', l)]

import json
for n, (code, lang, title, hl) in enumerate(((text1, 'text', 'bin/checkupfile (file offsets 0x1b54-0x1bf0, 0x2058-0x2084, 0x20c0-0x20dc) — only a 4-char magic and an additive checksum guard the image; no signature check', hl1),
                                             (text2, 'text', 'bin/update_main — magic -> partition table (0x3f00): "ALL2 Total Image (no check)"; erase + write follow, no crypto', hl2)), 1):
    (rd / '_work' / ('shot%d.json' % n)).write_text(json.dumps(dict(output=str(img / ('%d.png' % n)), lang=lang, start_line=1,
                                                                  hl_lines=hl, title=title, code=code)))
    r = subprocess.run([sys.executable, shot, str(rd / '_work' / ('shot%d.json' % n))], capture_output=True, text=True)
    print(n, r.returncode, r.stdout.strip()[-200:], r.stderr.strip()[-300:])
