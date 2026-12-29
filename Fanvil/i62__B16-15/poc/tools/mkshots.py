#!/usr/bin/env python3
"""Render the report screenshots with tools/shot/shot.py from REAL evidence files (no retyping of code or output).

The snippets are copied from
  evidence/static/libota.key_functions.txt   annotated llvm-objdump listing of the firmware's lib/libota.so
  evidence/static/cgi.upgrade_path.txt       annotated listing of webroot/cgi-bin/ota-upgrade-cgi
  evidence/l2_full_chain/transcript_full.txt qemu-arm run of the vendor updater (poc/run_l2_full.sh)
  evidence/l1_*                              full-system QEMU runs (poc/emu/run_l1.sh)
Lines starting with "; " or "# " and the "<n lines omitted>" markers are annotations added here; every other line
is verbatim.  The assembled text is stored next to the evidence in evidence/shots/*.txt.

usage: mkshots.py <poc dir> <report_dir> [--spec-only]
"""
import json
import os
import re
import subprocess
import sys

P = sys.argv[1].rstrip('/')
RD = sys.argv[2].rstrip('/')
EV = P + '/evidence'
SPEC_ONLY = '--spec-only' in sys.argv
SHOT = os.path.expanduser('~/FirmwareUpdateAudit/tools/shot/shot.py')


class Snip:
    def __init__(self):
        self.lines, self.hl = [], []

    def add(self, text, hl=False):
        self.lines.append(text.rstrip())
        if hl:
            self.hl.append(len(self.lines))

    def pick(self, rows, addrs, hl=()):
        """append listing rows (dict addr -> text) for the given addresses; missing ones abort"""
        for a in addrs:
            assert a in rows, 'address %#x not in listing' % a
            self.add(rows[a], a in hl)


def load(path, are, sep):
    """listing rows as dict addr -> '<addr><sep><instruction text>' (whitespace normalised, literal-pool rows dropped)"""
    rows = {}
    for l in open(path, encoding='utf-8', errors='replace'):
        m = re.match(are, l)
        if not m:
            continue
        text = re.sub(r'\s+', ' ', m.group(2)).strip()
        if re.match(r'^([0-9a-f]{2} ){4}\.word', text):
            continue
        rows[int(m.group(1), 16)] = '%x%s%s' % (int(m.group(1), 16), sep, text)
    return rows


def between(order, lo, hi):
    return [a for a in order if lo <= a <= hi]


libota = load(EV + '/static/libota.key_functions.txt', r'^\s*([0-9a-f]{4,5})\s+(.*)$', '  ')
LO = sorted(libota)
cgi = load(EV + '/static/cgi.upgrade_path.txt', r'^\s*([0-9a-f]{5}): (.*)$', ': ')
CG = sorted(cgi)

specs = []

# ---------------- 1.png : libota header gate = magic + CRC32 ----------------
s = Snip()
s.add('; lib/libota.so  (sha256 c0c54813...)  ARMv7 Thumb-2 shared object of the i62 firmware; addresses = ELF offsets')
s.add('; int ota_isValidTypeHdr(FILE *fp, TypeHdr *hdr, int (*log)(const char *, ...))            @ 0x4ccc')
s.add(';    fread(fp, 12) -> ota_ntoh_TypeHdr(hdr) -> the three comparisons below (no key, no signature):')
for a in between(LO, 0x4dac, 0x4de8):
    s.add(libota[a], a in between(LO, 0x4db2, 0x4dc0) or a in between(LO, 0x4dc2, 0x4dd0) or a in (0x4dd2, 0x4dd4, 0x4dd6, 0x4dd8))
s.add('; u32 ota_CrcTypeHdr(const void *hdr)        @ 0x64cc')
for a in between(LO, 0x64d4, 0x64e0):
    s.add(libota[a], True)
s.add('; u32 ota_CrcBinHdr(const void *hdr)          @ 0x64ec   (called by ota_ProgramBin, compared with hdr[0x104])')
for a in between(LO, 0x64f4, 0x6500):
    s.add(libota[a], True)
s.add('; ota_crc32_noinv @ 0x6478 = table-driven CRC-32 (poly 0xEDB88320, init 0xFFFFFFFF, no final xor) = zlib.crc32(data) ^ 0xFFFFFFFF')
specs.append(('1.png', 'text', 'lib/libota.so: ota_isValidTypeHdr (0x4ccc) + ota_CrcTypeHdr / ota_CrcBinHdr - the only authenticity checks are a fixed magic and CRC32 values stored in the image itself', s))

# ---------------- 2.png : ota_ProgramBin - header CRC, program, THEN payload CRC ----------------
s = Snip()
s.add('; lib/libota.so  int ota_ProgramBin(FILE *fp, log info, log err, PartTbl *tbl, u32 *crc_out, int *bank_out)   @ 0x5828')
s.add('; (1) 0x108-byte BinHdr: byte-swapped by ota_ntoh_BinHdr, then gated by CRC32 only')
for a in between(LO, 0x5868, 0x58a2):
    s.add(libota[a], a in between(LO, 0x588e, 0x58a2))
s.add('; ...  (first pass over the 11 entries: partition name lookup + size <= partition size; nothing cryptographic)')
s.add('; (2) second pass, per image entry {crc32, size, id}: stream + entry handed to ota_ProgramImage() - the flash write')
for a in between(LO, 0x5b5a, 0x5b6c):
    s.add(libota[a], True)
s.add('; (3) only AFTER ota_ProgramImage() returned: payload CRC32 (computed while writing) vs. entry.crc')
for a in between(LO, 0x5b8c, 0x5bd0):
    s.add(libota[a], a in between(LO, 0x5b9c, 0x5ba2) or a in between(LO, 0x5bc2, 0x5bd0))
s.add('; inside ota_ProgramImage() (0x4dfd), per target partition /dev/mtd<N>:')
pi = load(EV + '/static/libota.functions.txt', r'^\s*([0-9a-f]{4,5})\s\s+(.*)$', '  ')
s.add(';    sprintf("/dev/mtd%d") -> fopen("r+") -> ioctl(MEMGETINFO)')
for a in (0x5258, 0x525a, 0x526c):
    s.add(pi[a], a == 0x526c)
s.add(';    loop over 0x10000/0x4000-byte chunks of the image entry:')
for a in (0x5456, 0x55dc, 0x55f2):
    s.add(pi[a], a in (0x5456, 0x55f2))
specs.append(('2.png', 'text', 'lib/libota.so: ota_ProgramBin (0x5828) + ota_ProgramImage (0x4dfd) - CRC32 header gate, then flash_eraseall / pwrite to /dev/mtdN, payload CRC32 compared only after the write', s))

# ---------------- 3.png : the CGI upload path ----------------
s = Snip()
s.add('; webroot/cgi-bin/ota-upgrade-cgi  (sha256 d38d71d0..., stripped, non-PIE @ 0x10000), served by BusyBox httpd on :8080 in maintenance mode')
s.add('; static int basePacketHeaderCheck(u8 *pkt, u32 sys_pid, const char *magic)      @ 0x10d74')
for a in between(CG, 0x10d90, 0x10da6):
    s.add(cgi[a], a == 0x10d98)
s.add(';    image product id pkt[0x3c] == "1001" / "1002"  ->  product check skipped entirely:')
for a in (0x10dbc, 0x10dbe, 0x10dc2, 0x10dc4, 0x10dc8, 0x10dca, 0x10dcc, 0x10dd0, 0x10dd4, 0x10dd6, 0x10dde, 0x10de2, 0x10de4, 0x10de6, 0x10dea):
    s.add(cgi[a], a in (0x10dd4, 0x10dd6, 0x10de2, 0x10de4, 0x10de6, 0x10dea))
for a in (0x10dfc, 0x10dfe, 0x10e00, 0x10e02, 0x10e04, 0x10e0a, 0x10e0e, 0x10e10):
    s.add(cgi[a])
s.add('; ...  (else "Product ID not match" -> -1; /etc/groupId is absent on the device, the helper @0x10c64 then returns 0)')
s.add('; static int <upgrade handler>(int reboot, ...)   @ 0x11990   (REQUEST_METHOD=POST, QUERY_STRING page=upgrade*; logged as "wc_submit_upgrade ret")')
for a in (0x11b44, 0x11b98, 0x11ba2, 0x11ba6, 0x11baa, 0x11bac, 0x11bc4, 0x11bc8, 0x11bcc):
    s.add(cgi[a], a == 0x11bac)
s.add('; ...  (0x12294 = "Low software version": material-version nibbles, the only version gate)')
for a in (0x11be4, 0x11bee, 0x11bf2, 0x11bf4, 0x11bfe):
    s.add(cgi[a], a == 0x11bfe)
for a in (0x11c0a, 0x11c10):
    s.add(cgi[a], a == 0x11c10)
s.add('; ...  ("cannot read partition table..." on failure; TypeHdr.type must be 0)')
for a in (0x11c4c, 0x11c56, 0x11c5e, 0x11c60):
    s.add(cgi[a], a == 0x11c60)
s.add('; ...  (consume the closing MIME boundary)')
for a in (0x11c86, 0x11c8a, 0x11c94):
    s.add(cgi[a], a == 0x11c94)
for a in (0x11caa, 0x11cae, 0x11cb2, 0x11cb6, 0x11cba, 0x11cbe):
    s.add(cgi[a], a == 0x11cbe)
s.add('; (the only other branch prints "...Please Reboot to Activate..."; no password, session or cookie is ever read)')
specs.append(('3.png', 'text', 'webroot/cgi-bin/ota-upgrade-cgi: basePacketHeaderCheck (0x10d74) and the upgrade handler (0x11990, returned value logged as wc_submit_upgrade) - multipart POST body streamed into libota, no authentication call', s))

# ---------------- 4_emulation.png : Level 2, full vendor update chain ----------------
T = open(EV + '/l2_full_chain/transcript_full.txt', encoding='utf-8', errors='replace').read().split('\n')
s = Snip()


def tl(nums, hl=()):
    """append transcript line numbers (1-based); insert an omission marker for gaps"""
    last = None
    for n in nums:
        if last is not None and n > last + 1:
            s.add('; --- %d transcript lines omitted ---' % (n - last - 1))
        s.add(T[n - 1], n in hl)
        last = n


s.add('; poc/evidence/l2_full_chain/transcript_full.txt  (bash poc/run_l2_full.sh fs2296860 ota_full img . <out> t1_vendor t2_... t3_...)')
tl([1, 2])
s.add('; === vendor updater on t2_tampered_stale_crc.z: attacker rootfs, CRC32 fields left as shipped ===')
tl([747, 748, 853, 895], hl=(748,))
s.add(';    ... 0x750000 bytes of the tampered rootfs pwrite()n to /dev/mtd14 (rootfs1), then:')
tl([961, 962], hl=(961,))
tl([1017, 1019, 1020], hl=(1017, 1019))
tl([1021, 1023, 1026], hl=(1023, 1026))
s.add('; === vendor updater on t3_tampered_restamped.z: same attacker rootfs, CRC32 fields recomputed with poc/craft.py ===')
tl([1028, 1029, 1134, 1136, 1137, 1176, 1179], hl=(1029,))
s.add(';    ... (all four partitions programmed; lines omitted) ...')
tl([1757, 1758, 1760, 1761], hl=(1760,))
s.add(';    ^ stand-in limit: the lab flash has no A/B control block, so ota_switch_side() fails here (see README)')
tl([1762, 1763, 1764, 1765, 1766, 1767], hl=(1764, 1767))
specs.append(('4_emulation.png', 'text', 'Level 2 (qemu-arm, firmware libota.so unmodified): vendor ota_file_upgrade_from_fp() writes the attacker-built rootfs into flash once the CRC32 fields match', s))

# ---------------- 5_emulation.png : Level 1, full-system QEMU ----------------
s = Snip()
D = open(EV + '/l1_driver_stdout.txt', encoding='utf-8', errors='replace').read().split('\n')
for l in D:
    if re.match(r'^# 2026', l) or 'upgrade page:' in l or re.match(r'^\S+ t[0-9a-z_]+\s+\d+ B -> HTTP', l) or ' B -> HTTP' in l:
        s.add(l)
s.add(';   (every upload above: POST /cgi-bin/ota-upgrade-cgi?page=upgrade_and_reboot&action=submit, multipart field "filename",')
s.add(';    no Cookie / Authorization / token header -> guest console, poc/evidence/l1_fullsystem/t3_tampered_restamped.console.txt:)')
for f in open(EV + '/l1_fullsystem/t3_tampered_restamped.console.txt', encoding='latin1').read().replace('\r', '').split('\n'):
    if f.strip():
        s.add('    ' + f.rstrip())
s.add(';   -> HTTP response body, poc/evidence/l1_fullsystem/t3_tampered_restamped.http:')
for f in open(EV + '/l1_fullsystem/t3_tampered_restamped.http', encoding='latin1').read().split('\n'):
    if f.strip():
        s.add('    ' + f.rstrip(), True)
s.add('; guest state, poc/evidence/l1_fullsystem/guest_state.console.txt:')
for l in open(EV + '/l1_fullsystem/guest_state.console.txt', encoding='latin1').read().replace('\r', '').split('\n'):
    t = l.strip()
    if t.startswith('postdetect') or t.startswith('tcp') or 'httpd -h' in t or t.startswith('mtd nodes'):
        s.add('    ' + l.rstrip())
s.add('; second VM: the attacker-built firmware booted (poc/evidence/l1_forged_boot/marker.txt):')
for l in open(EV + '/l1_forged_boot/marker.txt', encoding='latin1').read().split('\n'):
    if l.strip():
        s.add('    ' + l.rstrip(), 'B16-15 POC' in l)
specs.append(('5_emulation.png', 'text', 'Level 1 (qemu-system-arm virt, vendor userland): unauthenticated upload to /cgi-bin/ota-upgrade-cgi reaches libota; the attacker-built firmware boots as uid 0', s))

os.makedirs(RD + '/image', exist_ok=True)
os.makedirs(EV + '/shots', exist_ok=True)
os.makedirs(RD + '/_work/shots', exist_ok=True)
for name, lang, title, snip in specs:
    base = name[:-4]
    open('%s/shots/%s.txt' % (EV, base), 'w').write(title + '\n' + '\n'.join(snip.lines) + '\n')
    spec = {'output': '%s/image/%s' % (RD, name), 'lang': lang, 'start_line': 1, 'hl_lines': snip.hl, 'title': title,
            'code': '\n'.join(snip.lines)}
    json.dump(spec, open('%s/_work/shots/%s.json' % (RD, base), 'w'), indent=1)
    mx = max(len(x) for x in snip.lines)
    print('%-16s %3d lines, %2d highlighted, longest line %d chars' % (name, len(snip.lines), len(snip.hl), mx))
    if not SPEC_ONLY:
        r = subprocess.run([sys.executable, SHOT, '%s/_work/shots/%s.json' % (RD, base)], capture_output=True, text=True)
        print('   shot.py rc=%d %s' % (r.returncode, (r.stderr or r.stdout).strip()[-200:]))
