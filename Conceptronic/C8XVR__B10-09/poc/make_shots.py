#!/usr/bin/env python3
"""B10-09 - build the evidence excerpts and render the report screenshots with tools/shot/shot.py.

usage: python3 -I make_shots.py <workdir> <evidence_dir> <image_dir> <shot.py>
  <workdir>     output of poc/unpack.py (only needed while the report is being produced)
  <evidence_dir> emulation_evidence/report_agent_20261229
"""
import json
import re
import subprocess
import sys
from pathlib import Path

SHOT = '/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py'
KERNEL_THREADS = re.compile(r'^\s*\d+ root\s+\d:\d\d \[')


def lines_of(path):
    return path.read_text(encoding='utf-8', errors='replace').split('\n')


def find(lines, needle, start=0):
    for i in range(start, len(lines)):
        if needle in lines[i]:
            return i
    raise SystemExit('marker not found: ' + needle)


def shot(spec_path, out_png, title, code, lang='text', start_line=1, hl=()):
    spec = {'output': str(out_png), 'lang': lang, 'start_line': start_line, 'title': title, 'code': code, 'hl_lines': list(hl)}
    spec_path.write_text(json.dumps(spec, indent=1))
    r = subprocess.run([sys.executable, '-I', SHOT, str(spec_path)], capture_output=True, text=True)
    print(Path(out_png).name, 'rc=%d' % r.returncode, (r.stdout + r.stderr).strip()[-120:])
    html = Path(out_png).with_suffix('.html')
    if html.exists():
        html.unlink()
    width = max(len(l) for l in code.split('\n'))
    print('   %d lines, longest line %d chars' % (len(code.rstrip('\n').split('\n')), width))


def main():
    work, ev, img = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    img.mkdir(parents=True, exist_ok=True)
    specs = work / 'shots'
    specs.mkdir(exist_ok=True)

    # --- 1 / 2: vendor boot scripts from the kernel-embedded initramfs (CramFS #1 -> uImage -> kernel) ---
    for n, name, first, last, hl, title in (
        (1, 'S90start_cramfs', 1, 29, [(17, 17), (23, 25)],
         'kernel-embedded initramfs #1 (Linux 3.10.0): etc/rcS.d/S90start_cramfs:1-29 - mount flash, ded -d, exec; no verification'),
        (2, 'S90start_yaffs2', 28, 67, [(29, 30), (53, 53), (61, 62)],
         'same initramfs: etc/rcS.d/S90start_yaffs2:28-67 - ded exit status is the only gate, then start.sh is executed'),
    ):
        src = (work / 'rootfs1/etc/rcS.d' / name).read_text().replace('\r', '').split('\n')
        code = '\n'.join(src[first - 1:last])
        shot(specs / ('%d.json' % n), img / ('%d.png' % n), title, code, 'bash', first, hl)

    # --- 3: davtool info (real server output) ---
    tl = lines_of(ev / 'davtool_info.txt')
    end = find(tl, '== new_10.bin inside each CramFS')
    code = '\n'.join(tl[:end]).rstrip('\n')
    hl = []
    for i, l in enumerate(tl[:end], 1):
        if l.startswith('  [0x') or 'XOR key =' in l or 'checksum ==' in l or '16-bit byte sum' in l or l.startswith('  descriptor @'):
            hl.append(i)
    shot(specs / '3.json', img / '3.png',
         'poc/davtool.py info on the vendor digicap.dav (server output): layout, clear descriptors, fixed XOR key recovered from the file',
         code, 'text', 1, hl)

    # --- 4: full-system emulation, serial console ---
    run = json.loads((ev / 'run.json').read_text())
    head = [
        '# $ qemu-system-arm -name B10-09-report -M virt,highmem=off -cpu cortex-a15 ' + chr(92),
        '#     -accel tcg,thread=single -smp 1 -m 512M -nodefaults -no-user-config -display none -monitor none ' + chr(92),
        '#     -serial unix:<sock> -no-reboot -kernel <vmlinuz-6.1.0-50-armmp> ' + chr(92),
        '#     -initrd <vendor initramfs CPIO of kernel #1, unmodified, + /lab/{early,observe}> ' + chr(92),
        "#     -append 'console=ttyAMA0,115200 rdinit=/lab/early panic=-1 loglevel=7'",
        '# run %s, %s s, QEMU terminated by poc/emu/run_vm.py' % (run['utc'][:19] + 'Z', run['elapsed_s']),
        '# serial console, ANSI escapes / CR removed; observer output first, then commands typed into the console shell',
    ]
    cl = lines_of(ev / 'console_clean.log')
    body = cl[find(cl, '=== LAB_SNAPSHOT_BEGIN'):find(cl, 'LAB_CMD_DONE', find(cl, '=== LAB_SNAPSHOT_BEGIN')) + 1]
    out = []
    for l in body:
        if KERNEL_THREADS.match(l):
            if out and not out[-1].startswith('    ...'):
                out.append('    ... (kernel threads omitted) ...')
            continue
        out.append(l)
    code = '\n'.join(head + out)
    start = len(head) + 1
    hl = [i for i in range(start, start + len(out)) if any(k in out[i - start] for k in (
        'uid=0(root)', 'inittab:3:', 'mount -t cramfs', '/bin/ded -d', 'Open hikded fail', 'start.sh&', 'ded exit='))]
    shot(specs / '4.json', img / '4_emulation.png',
         'full-system QEMU (qemu-system-arm virt) booting the vendor initramfs - serial console, root shell without login, vendor activation chain',
         code, 'text', 1, hl)

    # --- 5: level-2 qemu-user + vendor kernel driver strings ---
    q = lines_of(ev / 'qemu_user_ded.log')
    q = q[find(q, '$ qemu-arm'):]
    while q and q[-1] == '':
        q.pop()
    ks = [
        '',
        '# $ strings -a -t x <kernel Image #1: 9,081,632-byte ARM Linux 3.10.0 from uImage of CramFS #1> \\',
        "#   | grep -E 'hikded_ded|hik_ded.c|digicap encrypt|HIKDED_WORKKEY|hkabi_(decrypt_digicap|decrypt_workkey|'" + chr(92),
        "#                    'workkey|set_workkey)'",
    ]
    ks += [l for l in lines_of(ev / 'kernel_strings.txt') if re.search(
        r'hikded_ded|hik_ded\.c|digicap encrypt|HIKDED_WORKKEY|hkabi_(decrypt_digicap|decrypt_workkey|workkey|set_workkey)', l)]
    code = '\n'.join(q + ks)
    hl = [i for i in range(1, len(q) + 1) if any(k in q[i - 1] for k in ('-e         encrypt', '-d         decrypt', 'Open hikded fail', '[exit'))]
    hl += [len(q) + 1 + i for i in range(1, len(ks) + 1) if not ks[i - 1].startswith('#') and any(k in ks[i - 1] for k in (
        'digicap encrypt', 'hik_ded.c', "user's space", 'hkabi_decrypt_digicap', 'hkabi_set_workkey'))]
    shot(specs / '5.json', img / '5_emulation.png',
         'level-2 qemu-user: vendor /bin/ded (initramfs #1) offers encrypt/decrypt only; kernel hik_ded driver = symmetric engine with workkey ioctl',
         code, 'text', 1, hl)


if __name__ == '__main__':
    main()
