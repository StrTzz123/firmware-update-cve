#!/usr/bin/env python3
"""B08-07: build the screenshot specs from the real evidence files and render them with tools/shot/shot.py.

Usage: make_shots.py <report_dir>
Reads <report_dir>/poc/static/*.txt and <report_dir>/poc/emu/*, writes <report_dir>/image/{1,2,3,4_emulation,5_emulation}.png
Trailing "; ..." comments on disassembly lines are annotations; the raw listings are in poc/static/.
"""
import json, re, subprocess as sp, sys
from pathlib import Path

RD = Path(sys.argv[1]).resolve()
SHOT = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
PY = Path.home() / '.conda/envs/iotverify/bin/python'
H = 'home/app/hicore (sha256 59a72a9565a6…2871, ARMv7 EABI5, uClibc, stripped)'


def listing(name):
    """-> dict addr(int) -> (encoding, text) for every instruction line of a poc/static listing."""
    out = {}
    for l in (RD / 'poc/static' / name).read_text().splitlines():
        m = re.match(r'0x([0-9a-f]+):\s+([0-9a-f]{8})\s+(.*)$', l)
        if m:
            out[int(m.group(1), 16)] = (m.group(2), m.group(3).strip())
    return out


class Shot:
    def __init__(self, title):
        self.lines, self.hl, self.title = [], [], title

    def text(self, s, hl=False, width=108):
        while len(s) > width:                 # wrap long transcript lines at a space
            k = s.rfind(' ', 0, width)
            if k <= 0:
                break
            self.lines.append(s[:k])
            if hl:
                self.hl.append(len(self.lines))
            s = '      ' + s[k + 1:]
        self.lines.append(s)
        if hl:
            self.hl.append(len(self.lines))

    def sep(self, s):
        self.text('; ' + s)

    def ins(self, lst, lo, hi, notes=None):
        for a in range(lo, hi + 1, 4):
            code, txt = lst[a]
            note = (notes or {}).get(a, '')
            self.text('0x%06x:  %s  %-28s%s' % (a, code, txt, ('; ' + note.lstrip('*')) if note else ''), note.startswith('*'))

    def render(self, out):
        for l in self.lines:
            assert len(l) <= 116, (len(l), l)
        spec = {'output': str(out), 'lang': 'text', 'start_line': 1, 'code': '\n'.join(self.lines) + '\n',
                'hl_lines': self.hl, 'title': self.title}
        spec_path = RD / 'poc/shot_specs' / (out.stem + '.json')   # specs are kept with the poc; image/ holds PNGs only
        spec_path.write_text(json.dumps(spec, indent=1))
        r = sp.run([str(PY), '-I', str(SHOT), str(spec_path)], stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
        print(out.name, len(self.lines), 'lines; rc=%d' % r.returncode, r.stdout.strip()[-70:])
        html = out.with_suffix('.html')
        if html.exists():
            html.unlink()


cf = listing('checkFirmware_disasm.txt')
wf = listing('write_one_file_disasm.txt')
cv = listing('convertFirmHeader_disasm.txt')

# ---- 1: checkFirmware -----------------------------------------------------------------------------
s = Shot('1. ' + H + '  checkFirmware @ 0xF83B0  (system/upgrade/upgrade.c)')
s.ins(cf, 0xF83B0, 0xF83C8, {0xF83C8: 'malloc(len): decode scratch buffer'})
s.ins(cf, 0xF83D4, 0xF8434, {
    0xF83E0: '*convertFirmHeader(buf, tmp, len): 16-byte XOR "obfuscation", key in .rodata',
    0xF83F0: 'memcpy(buf, tmp, len): decoded header replaces the raw one',
    0xF8400: '*header "checksum" = plain byte sum of header[0x0C .. len)',
    0xF8428: 'r2 = *(u32 *)header[0]',
    0xF8430: '*magic must be "SWKH" (0x484B5753), else log + return 3'})
s.sep('... failure log path 0xF8438-0xF84C0 omitted')
s.ins(cf, 0xF84D0, 0xF84FC, {
    0xF84D4: '*header_length (header[8]) must equal the number of bytes read',
    0xF84DC: 'r3 = stored header_check_sum',
    0xF84E0: '*stored sum == computed byte sum',
    0xF84E8: 'r4 = device capability table 0xFC90BC (.bss, filled at runtime)',
    0xF84F4: '*language header[0x10] must equal the device value'})
s.sep('... device_class compare 0xF85B0-0xF85BC: header[0x14] == *(r4+0x14)')
s.ins(cf, 0xF8610, 0xF8624, {
    0xF8614: '*oemCode 0xFFFFFFFF is a wildcard',
    0xF8620: 'otherwise header[0x18] must equal the device oemCode'})
s.sep('... 15-byte loop 0xF8678-0xF86B0: header[0x1D+i] == device[i] or 0xFF wildcard')
s.ins(cf, 0xF8730, 0xF876C, {
    0xF8734: 'r1 = "checkFirmware" (log tag)',
    0xF874C: 'r1 = 0x6D5AE8 = "Lorex"',
    0xF8754: '*memcmp(header+0x31, "Lorex", 5)  <- the last check',
    0xF875C: '!= 0 -> return 3',
    0xF876C: 'return 0: firmware header accepted'})
s.render(RD / 'image/1.png')

# ---- 2: per-file checksum + write -----------------------------------------------------------------
s = Shot('2. ' + H + '  sys_upg_write_flash_one_file @ 0xF6350  (upgrade.c lines 1360 / 1371)')
s.ins(wf, 0xF6350, 0xF636C)
s.text('; r0 = table, r1 = index, r2 = file data, r3 = mode, [sp] = index')
s.ins(wf, 0xF638C, 0xF63DC, {
    0xF6394: 'r5 = &table[index]  (0x2C bytes per entry)',
    0xF6398: 'r3 = entry+0x20',
    0xF63B4: 'build the destination path -> "/home/hik/<name>"',
    0xF63C4: 'remove(path)',
    0xF63CC: 'r1 = "wb"',
    0xF63D0: '*fopen64(path, "wb"): file created BEFORE any check'})
s.sep('... log-level test 0xF63E0-0xF63F4 omitted')
s.ins(wf, 0xF63F8, 0xF6434, {
    0xF63F8: 'r4 = entry->size (entry+0x24)',
    0xF6414: '*per-file "checksum": plain byte sum of data[0 .. size)',
    0xF6420: '*',
    0xF642C: 'r3 = entry->checkSum (entry+0x28)',
    0xF6430: '*computed byte sum == stored byte sum',
    0xF6434: '*equal -> 0xF65BC: fwrite() loop writes this same buffer to flash'})
s.sep('0xF6438-0xF6450: not equal -> log "iChkSum=0x%x,pFileHead[%d].checkSum=0x%x error!!!" and return 3')
s.sep('0xF65BC: bl 0xF4CE4 (chunk size); 0xF65E8-0xF6608: loop { fwrite(data+off, 1, n, FILE*); off += n }')
s.render(RD / 'image/2.png')

# ---- 3: XOR key + FTP credentials ------------------------------------------------------------------
s = Shot('3. ' + H + '  .rodata: hard-coded XOR key (0x6D49F4) and FTP update credentials')
for l in (RD / 'poc/static/xor_key.txt').read_text().rstrip('\n').splitlines():
    s.text(l, 'ba cd bc fe' in l or 'd6 ca dd d3' in l)
s.sep('convertFirmHeader @ 0xF4AC0: XOR byte i with key[(i%16 + i/16) % 16]')
s.ins(cv, 0xF4AC4, 0xF4ADC, {0xF4AC4: 'r7 = 0x6D49F4 (literal at 0xF4BF4) = the 16-byte key', 0xF4ADC: '*ldm r7, {r0-r3}: key loaded from .rodata'})
s.ins(cv, 0xF4B18, 0xF4B4C, {0xF4B18: 'i = byte index', 0xF4B38: 'i % 16', 0xF4B48: 'key[(i%16 + block) % 16]', 0xF4B4C: '*dst[i] = src[i] ^ key[...]'})
s.ins(cv, 0xF4B7C, 0xF4B9C, {0xF4B84: '*block = (block + 1) % 16 after every 16 bytes'})
s.sep('FTP update channel: "hikvision" / "HV2013vis@n" / "RETR %s" / default server 72.167.183.48')
for l in (RD / 'poc/static/ftp_strings_xref.txt').read_text().splitlines():
    if l[:8] in ('6d5c68:', '6c8110:', '6d5e78:'):
        s.text(l, True)
    elif l.startswith(("'HV2013vis'", "'72.167.183.48'", "'RETR %s'")):
        s.text(re.sub(' {2,}', '  ', l), True)
    elif l.startswith('string vaddr'):
        s.text(' '.join(l.split()) + '  xrefs', l.startswith(('string vaddr 0x6D5C6C', 'string vaddr 0x6D5E80', 'string vaddr 0x6C8118')))
s.text('; functions holding those literals: 0xF8CDC sys_upg_net, 0xF96D8 sys_upg_ftp_check_version_ex, 0xF9F18 (same module)')
s.render(RD / 'image/3.png')

# ---- 4: Level-2 qemu-arm ---------------------------------------------------------------------------
log = (RD / 'poc/emu/l2_log.txt').read_text().splitlines()
s = Shot('4. Level 2: entry-patched vendor hicore under qemu-arm -L / (vendor uClibc) in a bwrap jail - poc/emu/l2_log.txt')


def block(key, keep):
    i = next(k for k, l in enumerate(log) if l.startswith('$') and key in l)
    out = [log[i]]
    for l in log[i + 1:]:
        if l.startswith('$'):
            break
        if any(k in l for k in keep):
            out.append(l)
    return out


def show(key, keep, hl):
    for l in block(key, keep):
        l = l.replace('python3 run_l2.py l2 ', 'qemu-arm -L / /hicore_stub /images/')
        l = l.replace(' 9 --rw /home/hik', ' 9   # /home/hik bound read-write')
        s.text(l, any(k in l for k in hl))
    s.text('...')


s.text('# [vendor] lines = return values printed by the stub right after each unmodified vendor function returned')
show('forged.dav 9', ('[stub] file[9]', '[stub]   size', 'calling sys_upg', '[vendor] checkFirmware', 'header_check_sum=', 'returned', 'exit='),
     ('returned 0', '0xbe6e', '0x13eeb', 'exit=0'))
show('tampered_stale_sum.dav 9', ('[stub] file[9]', '[stub]   size', 'calling sys_upg', '[vendor] checkFirmware', 'returned', 'iChkSum', 'exit='),
     ('iChkSum', 'returned 3', 'exit=3', 'returned 0'))
show('badmagic.dav', ('[vendor] checkFirmware', 'magic=', 'exit='), ('returned 3', 'SWKX', 'exit=3'))
show('baddevdes.dav', ('[vendor] checkFirmware', 'magic=', 'exit='), ('returned 3', 'exit=3'))
s.lines.pop()
s.text('; matrix.py summary: host-side check of what the vendor code wrote into the jail')
for l in (RD / 'poc/emu/l2_matrix_summary.txt').read_text().splitlines():
    if l.startswith(('02_', '04_', '05_')):
        head, *rest = l.split('; ')          # one verdict clause per line
        s.text(head, l.startswith(('04_', '05_')))
        for r in rest:
            s.text('        ' + r.strip(), l.startswith(('04_', '05_')))
s.render(RD / 'image/4_emulation.png')

# ---- 5: full-system in-guest run -------------------------------------------------------------------
con = [l.rstrip('\r') for l in (RD / 'poc/emu/fs_console.log').read_text().splitlines()]
run = (RD / 'poc/emu/fs_run.log').read_text().splitlines()
s = Shot('5. Full system: vendor userland on qemu-system-arm virt, vendor functions run natively in the guest - poc/emu/fs_console.log')
q = run[0].split(' ', 1)[1].replace(str(RD / '_work/verify'), '<work>')
parts, cur = [], ''
for tok in q.split(' '):
    if len(cur) + len(tok) + 1 > 92 and cur:
        parts.append(cur + ' \\')
        cur = '    ' + tok
    else:
        cur = (cur + ' ' + tok).strip()
parts.append(cur)
parts[0] = '$ ' + parts[0]
for p in parts:
    s.text(p)
start = next(i for i, l in enumerate(con) if 'in-guest verification begin' in l)
want = ('[lab]', '[vendor]', '[CRIT]', '[stub] file', '[stub]   size', 'chmod 4777', 'Linux version')
hl = ('returned 0', 'returned 3', 'iChkSum', 'chmod 4777', '0xbe6e')
for l in con[start:]:
    if any(w in l for w in want):
        s.text(l.replace(str(Path.home()), '~'), any(w in l for w in hl))
s.render(RD / 'image/5_emulation.png')
