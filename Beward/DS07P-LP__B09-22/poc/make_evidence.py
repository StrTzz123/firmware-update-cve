#!/usr/bin/env python3
"""Collect the evidence of the B09-22 report and render the screenshots (run from the report dir).

    python3 poc/make_evidence.py --run <rundir of poc/emu/run_poc.py> --ix3000 <unmodified ix3000>
                                 --udx <dir with the three vendor .udx> --pkgs <dir with poc*.udx> --fw <vendor .zip>

Needs the conda env ``iotverify`` (capstone + pygments) and ``node`` (tools/shot/render.js).
Writes poc/evidence/* and image/{1,2,3_emulation,4_emulation,5_emulation}.png.  Every line of the
evidence files is verbatim device/server output; long lines are wrapped (continuation = 4 spaces).
"""
import argparse
import hashlib
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN

HERE = pathlib.Path(__file__).resolve().parent
REPORT = HERE.parent
SHOT = pathlib.Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
WIDTH = 104


# ----------------------------------------------------------------------------- ELF helpers
class Elf:
    def __init__(self, path):
        self.data = data = open(path, 'rb').read()
        assert data[:4] == b'\x7fELF' and data[4] == 1 and data[5] == 1, 'not ELF32 LE'
        phoff, shoff = struct.unpack_from('<II', data, 0x1c)
        _pe, phnum, shentsize, shnum, shstrndx = struct.unpack_from('<HHHHH', data, 0x2a)
        ph = [struct.unpack_from('<8I', data, phoff + i * 32) for i in range(phnum)]
        self.loads = [(p[2], p[1], p[4]) for p in ph if p[0] == 1]
        sh = [struct.unpack_from('<10I', data, shoff + i * shentsize) for i in range(shnum)]
        stroff = sh[shstrndx][4]
        names = [data[stroff + s[0]:].split(b'\0', 1)[0].decode() for s in sh]
        got2sym, dynsym, dynstr, relplt = {}, None, None, None
        for s, name in zip(sh, names):
            if name == '.dynsym':
                dynsym = s
            elif name == '.dynstr':
                dynstr = s
            elif name == '.rel.plt':
                relplt = s
        for i in range(relplt[5] // 8):
            r_offset, r_info = struct.unpack_from('<II', data, relplt[4] + 8 * i)
            st_name, = struct.unpack_from('<I', data, dynsym[4] + 16 * (r_info >> 8))
            got2sym[r_offset] = data[dynstr[4] + st_name:].split(b'\0', 1)[0].decode()
        self.got2sym = got2sym

    def off(self, va, n=4):
        v, o, sz = next(s for s in self.loads if s[0] <= va and va + n <= s[0] + s[2])
        return o + va - v

    def word(self, va):
        return struct.unpack_from('<I', self.data, self.off(va))[0]

    def cstring(self, va, limit=60):
        o = self.off(va, 1)
        raw = self.data[o:].split(b'\0', 1)[0][:limit + 20]
        if len(raw) < 3 or not all(32 <= c < 127 or c in (9, 10) for c in raw):
            return None
        return raw[:limit].decode('ascii').replace('\n', '\\n')

    def plt(self, va):
        """Name of the dynamic symbol a 12-byte ARM PLT stub at <va> jumps to, or None."""
        try:
            w0, w1, w2 = struct.unpack_from('<3I', self.data, self.off(va, 12))
        except (StopIteration, struct.error):
            return None
        if (w0 & 0xfffff000) != 0xe28fc000 or (w1 & 0xfffff000) != 0xe28cc000 or (w2 & 0xfffff000) != 0xe5bcf000:
            return None

        def imm(w):
            return ((w & 0xff) >> (2 * ((w >> 8) & 0xf))) | ((w & 0xff) << (32 - 2 * ((w >> 8) & 0xf)) & 0xffffffff)
        got = va + 8 + imm(w0) + imm(w1) + (w2 & 0xfff)
        return self.got2sym.get(got)


def disasm(elf, start, end):
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
    md.skipdata = True
    out = []
    o = elf.off(start, end - start)
    for ins in md.disasm(elf.data[o:o + end - start], start):
        line = '%08x  %-8s %s' % (ins.address, ins.mnemonic, ins.op_str)
        notes = []
        m = ins.mnemonic.startswith('ldr') and re.match(r'\w+, \[pc, #(-?0x[0-9a-f]+|\d+)\]', ins.op_str)
        if m:
            lit = ((ins.address + 8) & ~3) + int(m.group(1), 0)
            try:
                word = elf.word(lit)
                note = '[%#x]=%#x' % (lit, word)
                s = elf.cstring(word) if 0x10000 <= word < 0x610000 else None
                note += " -> '%s'" % s if s else ''
                notes.append(note)
            except StopIteration:
                pass
        if ins.mnemonic in ('bl', 'blx', 'b', 'b.w') and ins.op_str.startswith('#'):
            name = elf.plt(int(ins.op_str[1:], 0))
            if name:
                notes.append('<- %s@plt' % name)
        if notes:
            line = (line + ' ' * (44 - len(line)) + '; ' + ', '.join(notes))
        out.append(line)
    return out


# ----------------------------------------------------------------------------- text helpers
def wrap(line, width=WIDTH):
    """Wrap a long line at separators; continuation lines are indented by 4 spaces."""
    out, guard = [], 0
    while len(line) > width and guard < 12:
        cut = max(line.rfind(sep, 4, width) for sep in (', ', ' ', '; '))
        if cut < 0:
            break
        out.append(line[:cut + (2 if line[cut:cut + 2] == ', ' else 1)].rstrip())
        line = '    ' + line[cut + (2 if line[cut:cut + 2] == ', ' else 1):].lstrip()
        guard += 1
    out.append(line)
    return out


class Listing:
    """Text with 1-based line numbers, to address hl_lines of shot.py."""

    def __init__(self):
        self.lines, self.marks = [], set()

    def add(self, text, hl=False):
        for line in text.split('\n') if isinstance(text, str) else text:
            for piece in wrap(line.rstrip('\n')):
                self.lines.append(piece)
                if hl:
                    self.marks.add(len(self.lines))

    def text(self):
        return '\n'.join(self.lines) + '\n'


def shot(name, title, listing, lang='text'):
    out = REPORT / 'image' / name
    out.parent.mkdir(exist_ok=True)
    spec = {'output': str(out), 'lang': lang, 'start_line': 1, 'title': title, 'code': listing.text(),
            'hl_lines': sorted(listing.marks)}
    spec_path = pathlib.Path(tempfile.mkdtemp(prefix='b09-22-shot-')) / (out.stem + '.json')
    spec_path.write_text(json.dumps(spec, ensure_ascii=False))
    r = subprocess.run([sys.executable, str(SHOT), str(spec_path)], capture_output=True, text=True)
    print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()[-300:])
    side = out.with_suffix('.html')
    if side.exists():
        side.unlink()
    return out


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'ix3000', 'udx', 'pkgs', 'fw'):
        ap.add_argument('--' + k, required=True, type=pathlib.Path)
    a = ap.parse_args()
    ev = REPORT / 'poc' / 'evidence'
    ev.mkdir(parents=True, exist_ok=True)
    elf = Elf(a.ix3000)
    sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

    # ---------------------------------------------------------------- static evidence
    ranges = {
        'ix3000_SS_NETMAIN_UpdateFile_0x69308_type0x10_checks.asm': [(0x694ac, 0x695c4), (0x69648, 0x69680)],
        'ix3000_SS_NETMAIN_Update_PathFileEx_0x69034_dispatch.asm': [(0x69034, 0x69308)],
        'ix3000_SS_NETMAIN_WriteFileToFlash_0x685a4.asm': [(0x685a4, 0x68afc)],
    }
    asm = {}
    for name, rs in ranges.items():
        asm[name] = ['; %s  (ARM ELF32 LE, stripped; VA = file offset + 0x10000; capstone; PLT names from .rel.plt)'
                     % a.ix3000.name] + sum((['; ---- VA %#x..%#x' % r] + disasm(elf, *r) for r in rs), [])
        (ev / name).write_text('\n'.join(asm[name]) + '\n')
    pick = lambda name, lo, hi: [l for l in asm[name] if re.match(r'^[0-9a-f]{8}  ', l) and lo <= int(l[:8], 16) < hi]

    # image/1: the only checks a .udx package goes through
    L = Listing()
    L.add("; ix3000 from DS07P-LP_3.1.0.0.4.27_part1.udx -> /usr/ix3000.tar -> usr/ix3000 (sha256 %s...)" % sha(a.ix3000)[:16])
    L.add("; SS_NETMAIN_UpdateFile @ VA 0x69308, file type 0x10 (.udx).  r8 = uploaded bytes, r5 = uploaded length")
    upd = 'ix3000_SS_NETMAIN_UpdateFile_0x69308_type0x10_checks.asm'
    L.add(pick(upd, 0x694ac, 0x694cc))
    L.add(pick(upd, 0x694e8, 0x69538))
    L.add("; ... (0x69538-0x69564: byte hdr[0x1a] must be 1, else 'error = not AntiThief version')")
    L.add(pick(upd, 0x69568, 0x695c4), hl=True)
    L.add("; ... (0x695b4: hdr[0x10] record count != 0; 0x6961c-0x69668: hdr[0x1f] == 1 'LNPR version',")
    L.add("; ...  hdr[0x0c] & platform value of the device (sub_0x93134), hdr[0x08] & 1 'invalid device type')")
    L.add(pick(upd, 0x6966c, 0x6968c), hl=True)
    shot('1.png', 'ix3000 SS_NETMAIN_UpdateFile @0x69308: the only checks on a .udx upload = 4 x magic 0x12345678, '
                  'record count and declared length (no signature / hash / CRC)', L)

    # image/2: record dispatcher
    L = Listing()
    L.add("; ix3000 SS_NETMAIN_Update_PathFileEx @ VA 0x69034: one iteration per .udx record; sp+8 = record path,")
    L.add("; r5 = record data, r7 = record size (all taken from the attacker-supplied directory table)")
    L.add(pick('ix3000_SS_NETMAIN_Update_PathFileEx_0x69034_dispatch.asm', 0x6920c, 0x692cc))
    # highlight: the run_once.sh branch and the system() call, and the generic write
    for i, line in enumerate(L.lines, 1):
        if re.match(r'^000692(0c|10|14|18|24|28|2c|34|48|50|58|60|70|74|a4|b0|b8)', line):
            L.marks.add(i)
    shot('2.png', 'ix3000 SS_NETMAIN_Update_PathFileEx @0x69034: record "run_once.sh" -> system("chmod a+x %s;sh %s &"); '
                  'any other record -> SS_NETMAIN_WriteFileToFlash(<absolute path>) + chmod 0777', L)

    # vendor / forged package headers
    dump = []
    for p in sorted(a.udx.glob('*.udx')) + [a.pkgs / n for n in ('poc.udx', 'poc_bad_len.udx', 'poc_bad_magic.udx')]:
        dump.append(subprocess.run([sys.executable, str(HERE / 'forge_udx.py'), 'dump', str(p)], capture_output=True,
                                   text=True, cwd=str(REPORT)).stdout.rstrip())
    (ev / 'udx_headers.txt').write_text('\n'.join(dump) + '\n')
    files = [a.fw, a.ix3000] + sorted(a.udx.glob('*')) + [a.pkgs / n for n in ('poc.udx', 'poc_bad_len.udx', 'poc_bad_magic.udx')]
    (ev / 'sha256_vendor_files.txt').write_text(''.join('%s  %s\n' % (sha(p), p.name) for p in files))

    # ---------------------------------------------------------------- emulation evidence
    for name in ('probes.txt', 'summary.json', 'qemu.log', 'vm.json'):
        shutil.copyfile(a.run / name, ev / name)
    console = (a.run / 'console.log').read_text(errors='replace').replace('\r', '').split('\n')
    probes = (a.run / 'probes.txt').read_text(errors='replace').split('\n')
    qargs = (a.run / 'qemu.log').read_text().split('\n')[0]
    vm = json.loads((a.run / 'vm.json').read_text())
    rc = [l for l in (a.run / 'qemu.log').read_text().split('\n') if l.startswith('qemu rc=')][-1]
    noise = ('GetOneVideoFrame check NetPacket error', 'xxxxx SS_ALARMIN_CheckSensorAlarm', 'aenc dev fail',
             'HI_MPI_AENC_GetStream')

    # HTTP transcript excerpt (verbatim lines of probes.txt, grouped per step)
    keep = re.compile(r'^(### |\$ uploaded|GET |POST |Authorization:|Host:|Content-Type|Content-Length|--- response|'
                      r'HTTP/|Server:|WWW-Authenticate:|Location:|Set-Cookie: login|OK,|Filename|Size|Request failed|'
                      r'Unauthorized$|Redirect$|admin$|user1$|total |drwx|--- )')
    L = Listing()
    L.add('# poc/evidence/probes.txt - verbatim excerpt (noise-free blocks kept whole, long lines wrapped)')
    L.add('# run of poc/emu/run_poc.py on the emulated device: %s' % rc)
    L.add('# ' + qargs.replace(str(pathlib.Path.home()), '~'))
    for line in probes:
        if line.startswith('=== boot') or line.startswith('### console.log'):
            continue
        if keep.search(line) or line == '':
            hl = bool(re.search(r'^HTTP/1\.[01] (401|302)|^OK,|^Request failed|^admin$', line))
            L.add(line, hl=hl)
    while L.lines and L.lines[-1] == '':
        L.lines.pop()
    (ev / 'excerpt_emulation_http.txt').write_text(L.text())
    shot('3_emulation.png', 'Full-system QEMU, live vendor ix3000 web server: unauthenticated upload -> 401; Administrator '
                            '(Digest) -> 2 negative controls rejected, forged .udx accepted', L)

    def console_lines(lo, hi):
        return ['%5d  %s' % (i, console[i - 1]) for i in range(lo, hi + 1) if i <= len(console) and console[i - 1] != ''
                and not any(n in console[i - 1] for n in noise)]

    head = ['# poc/evidence/console_excerpt.txt - guest console (ttyAMA0) of the same VM, "console.log:<line>: <text>";']
    head += ['# lines matching the repeated audio/sensor error patterns are omitted, nothing else was changed.']
    tail_start = max(i for i, l in enumerate(console, 1) if 'rebooting ...' in l)
    parts = {
        'boot': console_lines(1, 22),
        'unauth+badlen': console_lines(5813, 5938),
        'badmagic': console_lines(7035, 7051),
        'poc': console_lines(8158, 8262),
        'reboot': console_lines(tail_start - 1, len(console)),
    }
    (ev / 'console_excerpt.txt').write_text('\n'.join(head + sum(([',---- %s' % k] + v for k, v in parts.items()), [])) + '\n')

    L = Listing()
    L.add(head[0])
    L.add('# %s   %s' % (rc, qargs.split(' -kernel')[0].replace(str(pathlib.Path.home()), '~')))
    L.add(',---- unauthenticated request + upload, Digest login, first negative control (console.log:5813-5938)')
    for l in parts['unauth+badlen']:
        L.add(l, hl=bool(re.search(r'invalid auth|websDone\(401\)|userLevel = 3|Invalid firmware file length', l)))
    L.add(',---- second negative control (console.log:7035-7051)')
    for l in parts['badmagic']:
        L.add(l, hl=bool(re.search(r'invalid header flags', l)))
    shot('4_emulation.png', 'Device side (guest console): ix3000 enforces the login, rejects the two negative controls '
                            'exactly as the static checks predict', L)

    L = Listing()
    L.add(head[0])
    L.add('# %s   %s' % (rc, qargs.split(' -kernel')[0].replace(str(pathlib.Path.home()), '~')))
    L.add(',---- forged package poc.udx (sha256 %s...) uploaded as Administrator (console.log:8158-8262)'
          % sha(a.pkgs / 'poc.udx')[:16])
    for l in parts['poc']:
        L.add(l, hl=bool(re.search(r'Firmware upgrade file|B09-22 POC MARKER|b09_22_written_by_udx$|run_once.sh$|uid=0', l)))
    shot('5_emulation.png', 'Device side: the forged .udx is flashed record by record and its run_once.sh record runs '
                            'as root (Uid: 0 0 0 0) - the vendor program then reboots the device', L)
    print('vm', vm, '|', rc)


if __name__ == '__main__':
    main()
