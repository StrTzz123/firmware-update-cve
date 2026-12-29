#!/usr/bin/env python3
"""make_shots.py — render image/*.png of the B16-29 report with tools/shot/shot.py.

    python3 make_shots.py [--extract <dir>]     (default: also re-cuts the vendor script excerpts
                                                 from the unpacked package members in <dir>)

Every image is built from files that are kept in the report: poc/disasm/*.txt (annotated
llvm-objdump listings and vendor script excerpts with their real line numbers) and
poc/emu/evidence/* (raw guest console, lab shell transcript, qemu-user log).
"""
import json, pathlib, re, subprocess, sys

POC = pathlib.Path(__file__).resolve().parent
RD = POC.parent
IMG = RD / 'image'
SHOT = pathlib.Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'


def cut(extract):
    """Vendor script excerpts (package members `startapp` and `upgrade`) with their own line numbers."""
    def lines(name):
        return (pathlib.Path(extract) / name).read_bytes().decode('gbk', 'replace').split('\n')
    out = []
    st = lines('startapp')
    out.append('# ---- startapp (package member -> /flash/apps/startapp.sh), lines 195-225 ----')
    for i in range(195, 226):
        out.append('%4d  %s' % (i, st[i - 1].rstrip()))
    out.append('# ---- startapp, lines 510-543: boot-time branch taken after a web/TR-069 upload ----')
    for i in range(510, 544):
        out.append('%4d  %s' % (i, st[i - 1].rstrip()))
    (POC / 'disasm/vendor_startapp.txt').write_text('\n'.join(out) + '\n')
    up = pathlib.Path(extract).parent / 'upgrade.sh'
    if not up.exists():
        import gzip
        up = pathlib.Path(extract) / 'upgrade'
        u = gzip.decompress(up.read_bytes()[48:]).decode('gbk', 'replace').split('\n')
    else:
        u = up.read_bytes().decode('gbk', 'replace').split('\n')
    out = []
    out.append('# ---- upgrade (package member, gzip -> POSIX shell script), lines 18-34 ----')
    for i in range(18, 35):
        out.append('%4d  %s' % (i, u[i - 1].rstrip()))
    out.append('# ---- upgrade, lines 124-128: the member that becomes the boot script ----')
    for i in range(124, 129):
        out.append('%4d  %s' % (i, u[i - 1].rstrip()))
    out.append('# ---- upgrade, lines 286-293 ----')
    for i in range(286, 294):
        out.append('%4d  %s' % (i, u[i - 1].rstrip()))
    (POC / 'disasm/vendor_upgrade.txt').write_text('\n'.join(out) + '\n')


def asm(path):
    """Disassembly excerpt as stored in poc/disasm: drop the 'imm =' annotation suffix."""
    rows = []
    for line in (POC / 'disasm' / path).read_text().split('\n'):
        line = re.sub(r'\s+@ imm = #\S+', '', line)
        if line.strip():
            rows.append(line.rstrip())
    return rows


def console_rows():
    """Guest serial console lines (poc/emu/evidence/console_full.log) with their real line numbers."""
    raw = (POC / 'emu/evidence/console_full.log').read_bytes().replace(b'\r', b'').decode('latin1').split('\n')
    want = {
        1: ['LAB_DISK mounted, this is boot #1', 'LAB_READY uptime=48.00', 'rc.start sha256 e767a339'],
        2: ['LAB_DISK mounted, this is boot #2', '=== vendor rc.start (sha256 e767a339', 'old upgrade mode',
            'unzipapp: /tmp/package.ldf', 'unzip_package: UNZIPAPP', 'upgrade_gerneal: upgrade rc.start',
            'upgrade success...', 'Upgrade result 0', 'reboot for upgrade success...',
            'Reboot in start script upgrade ldf success'],
        3: ['LAB_DISK mounted, this is boot #3', '=== vendor rc.start (sha256 3164ea2a',
            'LAB_READY uptime=28.17', 'rc.start sha256 3164ea2a', 'POC_MARKER_BEGIN',
            'B16-29 PoC: attacker-controlled', 'POC_MARKER_END'],
    }
    marks = {}
    for i, l in enumerate(raw, 1):
        for b in (1, 2, 3):
            if 'LAB_DISK mounted, this is boot #%d' % b in l:
                marks[b] = i
    rows = []
    for b in (1, 2, 3):
        start = marks[b]
        end = marks.get(b + 1, len(raw) + 1)
        if b == 3:
            rows.append('--- boot #3: real kernel reboot, vendor rc.start is now the attacker file ---')
        elif b == 2:
            rows.append('--- boot #2: real kernel reboot, vendor startapp.sh finds /backup/apps/package.ldf ---')
        else:
            rows.append('--- boot #1: unmodified vendor application, web UI reachable (GET / -> 302, Login.htm 200) ---')
        for w in want[b]:
            for i in range(start, end):
                if w in raw[i - 1]:
                    rows.append('L%04d| %s' % (i, raw[i - 1].rstrip()[:104]))
                    break
            else:
                raise SystemExit('console line not found for boot %d: %r' % (b, w))
    shell = (POC / 'emu/evidence/boot3_check.log').read_text().replace('\r\n', '\n').split('\n')
    rows.append('--- lab shell on the same guest after boot #3 (poc/emu/evidence/boot3_check.log) ---')
    for w in ['boot #3', 'uid=0(root)', 'B16-29 PoC: attacker-controlled', '3164ea2a', '6fb0e6d6']:
        for l in shell:
            if w in l:
                rows.append('  $ ' + l[:104])
                break
    return rows


def gate_rows():
    """qemu-user log (poc/emu/evidence/md5check.log), re-wrapped to <= 110 columns."""
    rows = []
    for l in (POC / 'emu/evidence/md5check.log').read_text().split('\n'):
        if l.startswith('$ qemu-arm'):
            m = re.search(r'POC_TAG=(\S+)', l)
            rows.append('$ qemu-arm -L <guest> -E LD_PRELOAD=md5check_hook.so POC_TAG=%s ... /tmp/app' % m.group(1))
        elif l.startswith('POC_TAG '):
            m = re.match(r'POC_TAG (\S+) manifest=(\S+) ', l)
            rows.append('  POC_TAG %s manifest=%s' % (m.group(1), m.group(2)))
        elif l.startswith('POC_RESULT'):
            m = re.match(r'POC_RESULT (\S+) (\S+) manifest_md5=(\S+) calc_md5=(\S+) -> (.*)', l)
            rows.append('  POC_RESULT %s %s -> %s' % (m.group(1), m.group(2), m.group(5)))
            rows.append('      manifest_md5=%s  calc_md5=%s' % (m.group(3), m.group(4)))
    return rows


def shot(name, title, lang, rows, hl, start=1):
    rows = [r for r in rows]
    bad = [r for r in rows if len(r) > 112]
    assert not bad, 'line too long: %r' % bad[:2]
    spec = {'output': str((IMG / name).resolve()), 'lang': lang, 'start_line': start, 'hl_lines': [], 'title': title,
            'code': '\n'.join(rows)}
    for h in hl:
        idx = [i for i, r in enumerate(rows) if re.search(h, r)]
        assert idx, 'no line matches %r in %s' % (h, name)
        spec['hl_lines'] += [start + i for i in idx]
    (IMG / (name[:-4] + '.spec.json')).write_text(json.dumps(spec, indent=1))
    out = subprocess.run([sys.executable, '-I', str(SHOT), str(IMG / (name[:-4] + '.spec.json'))],
                         capture_output=True, text=True)
    print(out.stdout.strip().split('\n')[-1][:140], out.stderr.strip()[-200:])


def main():
    if '--extract' in sys.argv:
        cut(sys.argv[sys.argv.index('--extract') + 1])
    IMG.mkdir(exist_ok=True)
    asm1 = asm('http_upload_save_package.txt')
    i = lambda sub: [k for k, r in enumerate(asm1) if sub in r]
    shot('1.png', 'firmware (vendor app, Thumb): http_upload_save 0x14179c - upload type 0x20 skips header/CRC checks',
         'text', asm1, [r'cmp\s+r3, #0x20$', r'beq\.w\s+0x141ae8', r'load_package_data_proc', r'package\.tar\.gz'],
         start=1)
    rows = asm('md5_gate.txt')
    shot('2.png', 'firmware (vendor app): stage-2 MD5 gate - 3 of 41 members, digest read from the package itself',
         'text', rows, [r'bl       0x146744 <load_check_all_package_file_md5>', r'"/tmp/package/d_remote"',
                        r'"/tmp/package/firmware"', r'"/tmp/package/web"', r'"provision/product/package"',
                        r'<aos_stricmp>', r'file is damaged', r'^00146438  movs     r3, #0x3',
                        r'^0014638c  movs     r3, #0x6'],
         start=1)
    v = (POC / 'disasm/vendor_startapp.txt').read_text().split('\n')
    v = [r for r in v if r.strip()]
    u = [r for r in (POC / 'disasm/vendor_upgrade.txt').read_text().split('\n') if r.strip()]
    rows = v + [''] + u
    shot('3.png', 'package members startapp / upgrade (vendor shell, own line numbers) - package content run as root',
         'bash', rows, [r'^\s*221\s+/tmp/upgrade start', r'^\s*512\s+if \[ -f \$UPGRADE_FILE',
                        r'^\s*524\s+upgrade ', r'^\s*126\s+mv \$PACKAGE_DIR/\$file /flash/etc/',
                        r'^\s*288\s+upgrade_start'],
         start=1)
    rows = console_rows()
    shot('4_emulation.png', 'Full-system QEMU (arm virt, 3 boots): vendor chain installs forged package, rc.start runs as root',
         'text', rows, [r'L0759\| old upgrade mode', r'L0793\| upgrade_gerneal: upgrade rc.start', r'L0811\| upgrade success',
                        r'L0817\| Reboot in start', r'uid=0\(root\)', r'B16-29 PoC: attacker-controlled /flash'],
         start=1)
    rows = gate_rows()
    shot('5_emulation.png', 'qemu-user: vendor MD5-gate logic on official / forged / tampered inputs (poc/emu/md5check.sh)',
         'text', rows, [r'official (d_remote|firmware|web) -> ret=4', r'poc-pkg-rc\.start rc\.start -> ret=3',
                        r'tampered-official-manifest firmware -> ret=3', r'tampered-attacker-manifest firmware -> ret=4'],
         start=1)
    for html in IMG.glob('*.html'):
        html.unlink()
    for spec in IMG.glob('*.spec.json'):
        spec.unlink()
    print('images:', sorted(p.name for p in IMG.iterdir()))


if __name__ == '__main__':
    main()
