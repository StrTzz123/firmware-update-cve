#!/usr/bin/env python3
"""Render the five report screenshots from the real firmware binary and the saved emulation transcripts.

usage: make_shots.py --work <_work>       (needs <_work>/R1/nos and poc/emu/evidence/{l2_transcript.txt,
                                           vm_transcript_forged.txt, vm_transcript_stack.txt} from emu_gate.py
                                           and vm_poc.py; every line is real disassembly or real captured output)
"""
import argparse, json, os, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHOT = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'


def dis(nos, start, end):
    out = subprocess.run([sys.executable, '-I', str(HERE / 'nostool.py'), str(nos), 'dis', '0x%x' % start, '0x%x' % end],
                         capture_output=True, text=True, check=True).stdout
    lines = {}
    for l in out.splitlines():
        m = re.match(r'^([0-9a-f]{8})  [0-9a-f]{4} [0-9a-f]{4}   (\S+)\s+(.*?)\s*(?:;(.*))?$', l)
        assert m, l
        lines[int(m.group(1), 16)] = (m.group(2), m.group(3), (m.group(4) or '').strip())
    return lines


def fmt(mn, ops, note):
    s = '%-8s %-8s %s' % ('', mn, ops)
    if note:
        s += ' ' * max(1, 52 - len(s)) + ';' + note
    assert len(s) <= 112, s
    return s


class Listing:
    """Code lines with their real addresses; hl() takes addresses (or transcript keys)."""

    def __init__(self):
        self.lines, self.hl = [], []

    def comment(self, text):
        self.lines.append('; ---- ' + text)
        assert len(self.lines[-1]) <= 118, self.lines[-1]

    def code(self, d, start, end, hl=()):
        for addr in range(start, end + 1, 4):
            mn, ops, note = d[addr]
            self.lines.append('%08x  %s' % (addr, fmt(mn, ops, note)))
            if addr in hl:
                self.hl.append(len(self.lines))

    def text(self, lines, hl_keys):
        for l in lines:
            self.lines.append(l)
            assert len(l) <= 118, (len(l), l)
            if any(k in l for k in hl_keys):
                self.hl.append(len(self.lines))


def render(specs, image_dir):
    html = []
    for spec in specs:
        out = image_dir / spec['output']
        spec = dict(spec, output=str(out.resolve()))
        for l in spec['code'].splitlines():
            assert len(l) <= 118, (spec['output'], len(l), l[:70])
        sp = image_dir / ('spec-%s.json' % Path(spec['output']).name)
        sp.write_text(json.dumps(spec))
        r = subprocess.run([sys.executable, str(SHOT), str(sp)], capture_output=True, text=True)
        html.append(str(out.with_suffix('.html')))      # shot.py writes <name>.html next to <name>.png
        print(spec['output'], 'rc=%d' % r.returncode, (r.stdout.strip().splitlines() or [''])[-1][:90],
              r.stderr.strip()[-200:] if r.returncode else '')
        sp.unlink()
    for h in html:
        if os.path.exists(h):
            os.unlink(h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True)
    a = ap.parse_args()
    work = Path(a.work).resolve()
    nos = work / 'R1' / 'nos'
    image_dir = HERE.parent / 'image'
    image_dir.mkdir(exist_ok=True)
    ev = HERE / 'emu' / 'evidence'
    d = dis(nos, 0x00A7B4D8, 0x00A7B590)               # writeLocalFile call sites
    for s, e in ((0x00EB2CA8, 0x00EB306C), (0x00EB3094, 0x00EB3144), (0x00EB3170, 0x00EB336C), (0x00EB34FC, 0x00EB3640)):
        d.update(dis(nos, s, e + 4))                   # fsFileValidCheck around its two jump tables, fsImplWrite
    d.update(dis(nos, 0x00EB535C, 0x00EB5380))         # isImgPkg
    d.update(dis(nos, 0x00EB60E0, 0x00EB60F4))         # fsImgPkgCheck CRC32 compare
    d.update(dis(nos, 0x00EB6B1C, 0x00EB6B5C))         # fsSinglePkgCheck

    # 1) where the gate is called and which flags the download path passes
    L = Listing()
    L.comment('nos (R1.0): fsImplWrite @ 0x00EB34FC, 0x00EB35B4-0x00EB363C - the only check before a flash write')
    L.code(d, 0x00EB35B4, 0x00EB363C, (0x00EB35B8, 0x00EB35BC, 0x00EB35C4, 0x00EB35D4, 0x00EB3608, 0x00EB360C,
                                       0x00EB3618, 0x00EB361C, 0x00EB3638))
    L.comment('writeLocalFile @ 0x00A7B2F8 (TFTP/FTP/HTTP copy path): the two write flags it hands to fs_write_file')
    L.code(d, 0x00A7B4D8, 0x00A7B4E8, (0x00A7B4E4, 0x00A7B4E8))
    L.code(d, 0x00A7B578, 0x00A7B588, (0x00A7B584, 0x00A7B588))
    one = (L.lines, L.hl)

    # 2) what the gate checks for a *.img file
    L = Listing()
    L.comment('fsFileValidCheck @ 0x00EB2CA8, 0x00EB2CE4-0x00EB2CF0: flag 0x10 of the format record -> pkg/length dispatch')
    L.code(d, 0x00EB2CE4, 0x00EB2CF0, (0x00EB2CE8, 0x00EB2CEC))
    L.comment('0x00EB2D1C-0x00EB2D30 and 0x00EB2D80-0x00EB2DA4: single image -> fsSinglePkgCheck(&buf, hdr+0xC, &len)')
    L.code(d, 0x00EB2D1C, 0x00EB2D30, (0x00EB2D24, 0x00EB2D2C))
    L.code(d, 0x00EB2D80, 0x00EB2DA4, (0x00EB2D88, 0x00EB2DA0))
    L.comment('0x00EB2ECC-0x00EB2ED8, 0x00EB2F1C-0x00EB2F60: check flag 1 -> strncmp(buf+magicOff, fmt->magic) -> -33')
    L.code(d, 0x00EB2ECC, 0x00EB2ED8, (0x00EB2ED0,))
    L.code(d, 0x00EB2F1C, 0x00EB2F60, (0x00EB2F24, 0x00EB2F54, 0x00EB2F5C, 0x00EB2F60))
    L.comment('0x00EB30FC-0x00EB3108, 0x00EB3218-0x00EB3244: check flag 2 -> strncmp(buf+0x60, marker) -> -31')
    L.code(d, 0x00EB30FC, 0x00EB3108, (0x00EB3100,))
    L.code(d, 0x00EB3218, 0x00EB3244, (0x00EB321C, 0x00EB323C, 0x00EB3244))
    L.comment('isImgPkg @ 0x00EB5338, 0x00EB535C-0x00EB537C: the container test is a compare with "pkg\\0"')
    L.code(d, 0x00EB535C, 0x00EB537C, (0x00EB5360, 0x00EB536C, 0x00EB5374))
    L.comment('fsSinglePkgCheck @ 0x00EB6AC4, 0x00EB6B1C-0x00EB6B38: len >= header length field + 16, nothing else')
    L.code(d, 0x00EB6B1C, 0x00EB6B38, (0x00EB6B20, 0x00EB6B24, 0x00EB6B2C, 0x00EB6B34, 0x00EB6B38))
    two = (L.lines, L.hl)

    # 3) level 2: the vendor gate under Unicorn
    t2 = (ev / 'l2_transcript.txt').read_text().splitlines()
    keys2 = ('fmt record :', 'marker     :', 'stock image truncated by 1 byte', 'forged = vendor header',
             'bootable forged image', 'magic "nos.imX"', 'marker @0x60 blanked', 'check families forced on',
             'length field @0xC zeroed', 'truncated by 1 byte (no magic')
    hl3 = [i for i, l in enumerate(t2, 1) if any(k in l for k in keys2) or l.startswith('RESULT')]
    for i, l in enumerate(t2, 1):                      # the "-> accepted/rejected" line after each highlighted test
        if i in hl3 and i < len(t2) and t2[i].lstrip().startswith('-> '):
            hl3.append(i + 1)
    hl3 = sorted(set(hl3))

    # 4) level 1: the forged image boots and runs attacker code
    t4 = (ev / 'vm_transcript_forged.txt').read_text().splitlines()
    keys4 = ('forged.img', '::once:/etc/slave.sh', 'telnetd -l sh -p 2323', 'ATTACKER-IMAGE-RAN uid=0', '| uid=0 gid=0',
             '| forged by the B09-25 PoC', 'login/password prompts seen')
    hl4 = [i for i, l in enumerate(t4, 1) if any(k in l for k in keys4)]

    # 5) level 1: the vendor stack-distribution scripts (LAB B, the grep-that-matches-itself demo, stays in the
    #    transcript on disk and is left out of the screenshot)
    t5 = (ev / 'vm_transcript_stack.txt').read_text().splitlines()
    cut_b = [i for i, l in enumerate(t5) if '==== LAB B' in l][0]
    cut_c = [i for i, l in enumerate(t5) if '==== LAB C' in l][0]
    t5 = t5[:cut_b] + t5[cut_c:]
    hl5 = []
    for key, n in (('udpsvd -vE 0.0.0.0 69 tftpd -c $tftpd_path', 0), ('telnetd -l sh', 0), ('telnetd -l sh', 1),
                   ('console::respawn:-/bin/sh', 0), ('WRQ mnt/flash/poc_b0925.txt', 0), ('RRQ mnt/flash/poc_b0925.txt', 0),
                   ('WRQ mnt/flash/nos.img', 0), ('host md5 of the sent data (24600 bytes)', 0),
                   ('/mnt/flash/nos.img', 0), ('/mnt/flash/nos.img', 1),     # stand-in before / file after the overwrite
                   ('| uid=0 gid=0', 0), ('| uid=0 gid=0', 1),
                   ('0.0.0.0:69', 0), (':::23', 0), ('recv signal 11', 0)):
        hits = [i for i, l in enumerate(t5, 1) if key in l]      # absolute line numbers (start_line = 1)
        hl5.append(hits[n])
    hl5 = sorted(set(hl5))

    specs = [
        {'output': '1.png', 'lang': 'text', 'start_line': 1, 'hl_lines': one[1], 'code': '\n'.join(one[0]),
         'title': 'nos (R1.0): fsImplWrite calls the gate fsFileValidCheck; writeLocalFile passes the write flags (0x00EB360C)'},
        {'output': '2.png', 'lang': 'text', 'start_line': 1, 'hl_lines': two[1], 'code': '\n'.join(two[0]),
         'title': 'nos (R1.0): fsFileValidCheck, isImgPkg, fsSinglePkgCheck: "nos.img" magic, marker, pkg test, length field - no digest'},
        {'output': '3_emulation.png', 'lang': 'text', 'start_line': 1, 'hl_lines': hl3, 'code': '\n'.join(t2),
         'title': 'Level 2, Unicorn, unpatched vendor nos (ARM BE8): fsFileValidCheck on stock, forged and truncated images'},
        {'output': '4_emulation.png', 'lang': 'text', 'start_line': 1, 'hl_lines': hl4, 'code': '\n'.join(t4),
         'title': 'Level 1, qemu-system-arm virt: initramfs of the forged image boots, attacker script runs as root'},
        {'output': '5_emulation.png', 'lang': 'text', 'start_line': 1, 'hl_lines': hl5, 'code': '\n'.join(t5),
         'title': 'Level 1, qemu-system-arm virt, stock R1.0 initramfs: /etc/server.sh and /etc/slave.sh PoC transcript'},
    ]
    render(specs, image_dir)
    return 0


if __name__ == '__main__':
    sys.exit(main())
