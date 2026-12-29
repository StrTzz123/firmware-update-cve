#!/usr/bin/env python3
"""Build the static-evidence screenshots of the B15-17 report from the real llvm-objdump listings.
usage: mkshots_static.py <_work dir> <report_dir>
The listings are produced with
  llvm-objdump -d --triple=thumbv7-linux-gnueabihf --no-show-raw-insn <elf> | poc/tools/annot.py <elf> -
(see poc/tools/).  Only formatting happens here: instructions and the resolved string operands are the
tool output; lines starting with ';' are added comments that name the quoted string/PLT target."""
import json, re, subprocess, sys
from pathlib import Path

W, RD = Path(sys.argv[1]), Path(sys.argv[2])
SHOT = str(Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py')
addr_re = re.compile(r'^\s*([0-9a-f]+):\s+(.*?)(\s+@ imm = .*)?$')

def load(name):
    out = []
    for l in (W / 'out' / name).read_text(errors='replace').split('\n'):
        m = addr_re.match(l)
        if m:
            ins = m.group(2).rstrip()
            note = ''
            if '-> ' in ins:
                ins, note = ins.split('-> ', 1)
                note = note.rstrip()
                ins = ins.split('        ')[0].rstrip()
                note = '    ; -> ' + note if note else ''
            out.append((int(m.group(1), 16), ins + note))
    return out

class Text:
    def __init__(self): self.lines, self.addr = [], {}
    def comment(self, s): self.lines.append('; ' + s)
    def blank(self): self.lines.append('')
    def add(self, src, a, b, comments=None):
        for ad, ins in src:
            if a <= ad < b:
                self.addr[ad] = len(self.lines) + 1
                c = (comments or {}).get(ad)
                self.lines.append('  %6x  %s%s' % (ad, ins, ('    ; ' + c) if c else ''))

def render(name, title, text, hl_addr):
    code = '\n'.join(text.lines) + '\n'
    hl = []
    for a, b in hl_addr:
        if b is None:
            if a in text.addr: hl.append(text.addr[a])
        else:
            rng = [text.addr[x] for x in sorted(text.addr) if a <= x <= b]
            if rng: hl.append([rng[0], rng[-1]])
    spec = dict(output=str(RD / 'image' / name), lang='text', start_line=1, hl_lines=hl, title=title, code=code)
    (W / 'out' / (name.replace('.png', '.spec.json'))).write_text(json.dumps(spec, indent=1))
    (W / 'out' / (name.replace('.png', '.txt'))).write_text(code)
    r = subprocess.run([sys.executable, '-I', SHOT, str(W / 'out' / name.replace('.png', '.spec.json'))],
                       capture_output=True, text=True)
    print(name, 'rc=%d' % r.returncode, 'lines=%d' % len(text.lines), 'hl=%s' % hl, (r.stderr or r.stdout)[-300:].strip())

lib = load('libota.annot.txt')
xg = load('xgui.pkt.annot.txt')
cgi = load('cgi.annot.txt')

# 1. ota_isValidTypeHdr + the two CRC helpers -------------------------------------------------
t = Text()
t.comment('lib/libota.so (sha256 47c2e2fd...), stripped, ARMv7 Thumb-2; addresses are ELF offsets')
t.comment('int ota_isValidTypeHdr(FILE *fp, TypeHdr *hdr, int (*log)(const char *, ...))   @ 0x5283')
t.add(lib, 0x534a, 0x53bc, {0x5352: 'fread(hdr, 1, 12, fp)  (robust-read wrapper 0x5183)',
                           0x5378: 'ntohl() the three words', 0x5380: 'expected magic 0x7d9f8001',
                           0x538e: 'ota_CrcTypeHdr(hdr) = crc32_noinv(0xffffffff, hdr, 8)', 0x53b2: 'return 1  (header accepted)'})
t.blank()
t.comment('u32 ota_CrcTypeHdr(TypeHdr *h)   @ 0x73dd                    u32 ota_CrcBinHdr(BinHdr *h)   @ 0x73fb')
t.add(lib, 0x73dc, 0x741a, {0x73e4: 'len = 8  -> crc32_noinv', 0x7402: 'len = 0x104 -> crc32_noinv'})
render('1.png', 'lib/libota.so: ota_isValidTypeHdr (0x5283) + ota_CrcTypeHdr/ota_CrcBinHdr — the only "authenticity" checks are a fixed magic and a CRC32 stored in the image itself',
       t, [(0x5376, 0x538a), (0x538c, 0x539a), (0x53b2, None), (0x73e4, 0x73ec), (0x7402, 0x740c)])

# 2. ota_ProgramBin -----------------------------------------------------------------------------
t = Text()
t.comment('lib/libota.so  int ota_ProgramBin(FILE *fp, mtd_partition *table, int (*log)(...), int *targetSide)   @ 0x5f71')
t.add(lib, 0x5fd6, 0x6012, {0x5fd6: 'byte-swap the 0x108-byte header (11 x {crc32,size,id} + date + crc)',
                           0x5fde: 'crc32_noinv(0xffffffff, hdr, 0x104)', 0x5fec: 'compare with hdr[0x104] (stored in the image)',
                           0x6008: '"Software Upgrade Failed - APP file header bad crc 0x%x 0x%x"'})
t.blank()
t.comment('per entry (first pass): size of the image-controlled entry must fit the flash partition')
t.add(lib, 0x61a6, 0x620a, {0x61c6: 'entry.size <= partition.size ?', 0x6200: '"... %s size (0x%x) exceeds flash partition (0x%x) ..."'})
t.blank()
t.comment('per entry (second pass): write, then compare the CRC32 accumulated over the bytes just written')
t.add(lib, 0x625e, 0x6262)
t.add(lib, 0x62a8, 0x6326, {0x62be: 'ota_ProgramImage(fp, idx, size, ...)  -> fopen("/dev/mtd%d","r+"), pwrite() @0x5a0c; returns the crc32 of the bytes written',
                           0x62f2: 'entry.crc (from the image)  ==  crc32_noinv(payload) returned by ota_ProgramImage ?',
                           0x631c: '"Software Upgrade Failed. %s CRC 0x%x write failed, should be 0x%x..."'})
render('2.png', 'lib/libota.so: ota_ProgramBin (0x5f71) — header CRC32, size<=partition, pwrite to /dev/mtdN via ota_ProgramImage (pwrite @0x5a0c), payload CRC32 compared after the write; no signature, key or certificate anywhere',
       t, [(0x5fd6, 0x5fee), (0x61c6, 0x61c8), (0x62be, None), (0x62f2, 0x62f8), (0x631c, None)])

# 3. entry points: XGUI and the CGI both call ota_file_upgrade_from_fp; tail of the chain ---------
t = Text()
t.comment('usr/sbin/XGUI  packetUpdateFullImageFromFd (0x3255e1), branch for file tag "BINN"')
t.add(xg, 0x3262f4, 0x32634c, {0x3262fc: 'fdopen(dup(fd), "rb")', 0x32630e: 'ota_file_upgrade_from_fp(fp, 0, len)   <- the same unchecked flash routine',
                              0x326316: 'return value == -1 ?  (anything else counts as success, incl. 0 = "rejected header")',
                              0x32632a: '"%s ota update bin ok"', 0x326344: 'fopen("/userdata/upgraded", "w+")  -> reboot follows'})
t.blank()
t.comment('webroot/cgi-bin/ota-upgrade-cgi  upgrade handler (0x11e4d)')
t.add(cgi, 0x11fe2, 0x12000, {0x11ff4: 'ota_file_upgrade_from_fp(stdin, 0, n)   <- same routine', 0x11ffe: 'only -1 is an error'})
t.add(cgi, 0x12018, 0x1204a, {0x12038: 'system("reboot -f")  when page=upgrade_and_reboot'})
t.blank()
t.comment('lib/libota.so  ota_file_upgrade_from_fp (0x682d), tail: activate the freshly written bank')
t.comment('(earlier in the same function: ota_isValidTypeHdr @0x6896 -> ota_flash_partition_get_table @0x68ac -> ota_ProgramBin @0x68f6)')
t.add(lib, 0x692c, 0x6948, {0x693e: 'unifirmware packet handler (0x655d): magic 0x8ca09112, ota_Crc, pid memcmp, ota_ProgramBin'})
t.add(lib, 0x6964, 0x69c0, {0x6986: 'ota_switchSides(table, name)   <- A/B control block', 0x6998: 'ota_setUpgraded(1)',
                           0x69be: '"Software Upgrade Successful. Please Reboot to Activate..."'})
render('3.png', 'Entry points converge on libota.so: XGUI packetUpdateFullImageFromFd (0x32630e) and ota-upgrade-cgi (0x11ff4) call ota_file_upgrade_from_fp, which ends in ota_switchSides + ota_setUpgraded',
       t, [(0x32630e, None), (0x326316, None), (0x11ff4, None), (0x11ffe, None), (0x12038, None), (0x6986, None), (0x6998, None), (0x69be, None)])
