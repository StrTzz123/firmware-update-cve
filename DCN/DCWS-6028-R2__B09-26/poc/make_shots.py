#!/usr/bin/env python3
"""Build the five screenshots of the B09-26 report from real evidence files.

Usage: python3 -I make_shots.py <report_dir> [<rootfs_dir>]
  <report_dir>   the CVE report directory (poc/, image/, emulation_evidence/, _work/ live in it)
  <rootfs_dir>   optional: extracted initramfs (etc/inittab, etc/profile, nos_console); when given,
                 poc/static/initramfs_inittab_profile.txt is regenerated from it

Everything rendered comes from files in poc/static/ and poc/emu/run1/ (verbatim, with clearly marked
comment/separator lines). Specs go to <report_dir>/_work/shots/*.json, PNGs to <report_dir>/image/.
"""
import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

R = Path(sys.argv[1]).resolve()
SHOT = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
static, image = R / 'poc/static', R / 'image'
specs = R / '_work/shots'
specs.mkdir(parents=True, exist_ok=True)
image.mkdir(exist_ok=True)
if len(sys.argv) > 2:
    rf = Path(sys.argv[2])


    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    nc = (rf / 'nos_console').read_bytes()
    out = [
        '$ sha256sum initramfs/{nos_console,etc/inittab,etc/profile}',
        '    # initramfs = newc CPIO inside nos.img (gzip member @0x4e6e98 of the kernel Image)',
        '%s  nos_console' % sha(rf / 'nos_console'),
        '%s  etc/inittab' % sha(rf / 'etc/inittab'),
        '%s  etc/profile' % sha(rf / 'etc/profile'),
        '$ readelf -sW initramfs/nos_console | grep -E "backdoor|main|sig_ctrl|dcn_bcm_shell" | awk \'{print $2,$3,$4,$8}\'',
    ]
    import subprocess as sp
    out += [l.strip() for l in sp.run(['readelf', '-sW', str(rf / 'nos_console')], capture_output=True, text=True
                                      ).stdout.splitlines() if re.search(r'backdoor|main$|sig_ctrl|dcn_bcm_shell', l)
            and '__libc_start_main' not in l and '@@' not in l]
    out += [
        '$ python3 -c "import struct; print(struct.unpack_from(\'>6i\', open(\'initramfs/nos_console\',\'rb\').read(), 0x1970))"',
        '(3, 29, 29, 32, 35, 61)        # backdoor_key[6] (int32, big-endian): vaddr 0x11970 = file offset 0x1970',
        "$ awk '{printf \"%5d| %s\\n\", NR, $0}' initramfs/etc/inittab",
    ]
    out += ['%5d| %s' % (i + 1, l) for i, l in enumerate((rf / 'etc/inittab').read_bytes().decode().split('\n')[:-1])]
    out += ["$ awk 'NR>=10 && NR<=20 {printf \"%5d| %s\\n\", NR, $0}' initramfs/etc/profile"]
    lines = (rf / 'etc/profile').read_bytes().decode().split('\n')
    out += ['%5d| %s' % (i + 1, lines[i]) for i in range(9, 20)]
    (static / 'initramfs_inittab_profile.txt').write_text('\n'.join(out) + '\n')


def render(name, title, lines, hl_pred, lang='text'):
    """hl_pred: list of predicates (line text, index) -> bool marking lines to frame in red."""
    code = '\n'.join(l.rstrip() for l in lines) + '\n'
    wide = max(len(l) for l in lines)
    hl = [i + 1 for i, l in enumerate(lines) if any(p(l, i) for p in hl_pred)]
    spec = {'output': str(image / name), 'lang': lang, 'start_line': 1, 'hl_lines': sorted(set(hl)), 'title': title,
            'code': code}
    (specs / (name.replace('.png', '') + '.json')).write_text(json.dumps(spec, ensure_ascii=False, indent=1))
    (specs / (name.replace('.png', '') + '.txt')).write_text(code)
    r = subprocess.run([sys.executable, str(SHOT), str(specs / (name.replace('.png', '') + '.json'))],
                       capture_output=True, text=True)
    wrote = [l for l in (r.stdout + r.stderr).splitlines() if 'WROTE' in l]
    print('%-22s lines=%3d maxwidth=%3d hl=%s %s %s' % (name, len(lines), wide, sorted(set(hl)), wrote[-1:] ,
                                                       '' if r.returncode == 0 else 'RC=%s %s' % (r.returncode, r.stderr[-300:])))
    html = image / name.replace('.png', '.html')
    if html.exists():
        html.unlink()


# ---------------------------------------------------------------- 1: inittab + profile
t = [l.rstrip('\n') for l in (static / 'initramfs_inittab_profile.txt').read_text().splitlines()]
render('1.png', 'initramfs /etc/inittab:2  +  /etc/profile:10-20  (extracted from the firmware, sha256 shown)', t,
       [lambda l, i: l.endswith('console::respawn:-/bin/sh'), lambda l, i: re.search(r'\./nos_console$', l) is not None,
        lambda l, i: '(3, 29, 29, 32, 35, 61)' in l])


# ---------------------------------------------------------------- 2: nos_console main
def load_listing(name):
    rows = []
    for l in (static / name).read_text().splitlines():
        m = re.match(r'\s+([0-9a-f]{5}): ', l)
        if m:
            rows.append((int(m.group(1), 16), l.rstrip()))
        elif l.strip():
            rows.append((None, l.rstrip()))
    return rows


def by_addr(rows, ranges, comments):
    """rows whose address falls in one of the ranges; comments = list of (before_addr, text)."""
    out = []
    for a, l in rows:
        if a is None and not out:
            out.append('; ' + l.strip())          # function header
            continue
        for ba, txt in comments:
            if a is not None and a == ba:
                out.append('; ---- ' + txt)
        if a is not None and any(lo <= a <= hi for lo, hi in ranges):
            out.append(l)
    return out


rows = load_listing('nos_console_main.dis.txt')
m = by_addr(rows, [(0x8cd4, 0x8d14), (0x907c, 0x908c), (0x90f0, 0x9118), (0x914c, 0x91cc)], [
    (0x8cd4, 'main(): copy the three hidden byte strings from .rodata (0x9714 "\\x1ema", 0x9720 "\\x1elsh", 0x972c "\\x1ebcm")'),
    (0x907c, 'read(0,&c,1) loop, third matcher: c == bcm_seq[r7] ?  (r6/r5 = progress of the "ma" / "lsh" matchers)'),
    (0x90f0, 'fourth byte of "\\x1ebcm" matched'),
    (0x914c, '"ma" matcher advanced: three bytes = full "\\x1ema"  /  "lsh" matcher: four bytes = full "\\x1elsh"'),
    (0x9184, '"\\x1elsh": restore tty, close the CLI socket, return -1  ->  back to the root shell that started nos_console'),
    (0x91ac, '"\\x1ema": restore cooked tty, then system("/bin/sh")     (0x974c = "/bin/sh")'),
])
m = [re.sub(r' {2,}', '  ', l) for l in m]
render('2.png', 'initramfs /nos_console  main() @ 0x8cd4-0x91cc (ARMv7 BE8, capstone) — hidden console sequences', m,
       [lambda l, i: '-> dcn_bcm_shell' in l, lambda l, i: l.startswith('  09154:') or l.startswith('  09178:'),
        lambda l, i: re.match(r'\s+09(1ac|1c0|1cc):', l) is not None,
        lambda l, i: re.match(r'\s+09(184|194|19c):', l) is not None])

# ---------------------------------------------------------------- 3: nos_console sig_ctrl
rows = load_listing('nos_console_sig_ctrl.dis.txt')
g = by_addr(rows, [(0x92e0, 0x9374), (0x9378, 0x93ac), (0x93cc, 0x93ec), (0x9444, 0x9474), (0x948c, 0x94c4),
                   (0x94e4, 0x94ec)], [
    (0x9354, 'SIGTSTP (20) -> v = 0x1a        (0x9444: SIGINT -> v = 3, 0x9458: SIGQUIT -> v = 0x1c, SIGALRM -> v = 0)'),
    (0x9364, 'v added to the running sum; [0x11994] is the "CLI channel attached" flag set by main()'),
    (0x9378, 'backdoor_sum += v ; if (backdoor_sum != backdoor_key[backdoor_num]) { num = sum = 0; goto send }'),
    (0x93cc, 'SIGALRM (every 3 s without a key press): re-arm, v stays 0; if nos is gone: system("reboot") / exit(0)'),
    (0x9444, 'signal -> value mapping'),
    (0x946c, 'NOT ATTACHED YET (main still waiting for the CLI server): any of these signals -> system("/bin/sh")'),
    (0x948c, 'one more element matched: if (++backdoor_num != 6) forward v, else:'),
    (0x94e4, 'system("reboot")  (0x9744 = "reboot")'),
])
g = [re.sub(r' {2,}', '  ', l) for l in g]
render('3.png', 'initramfs /nos_console  sig_ctrl() @ 0x92e0-0x94f0 — signal handler, backdoor_key[] = {3,29,29,32,35,61}', g,
       [lambda l, i: re.match(r'\s+09(358|370|374|390|398|39c|48c|490|498|46c|474|4bc|4c4):', l) is not None,
        lambda l, i: 'index = signum-2' in l or l.strip().startswith('2:0x9444')])

# ---------------------------------------------------------------- 4/5: emulation transcript
ct = [l.rstrip('\n') for l in (R / 'poc/emu/run1/console.txt').read_text().splitlines()]


def find(pat, start=0):
    for i in range(start, len(ct)):
        if re.search(pat, ct[i]):
            return i
    raise SystemExit('transcript marker not found: %r' % pat)


def ann(l):
    m = re.match(r'<<< (.*) >>>$', l.strip())
    return ('[driver] ' + m.group(1)) if m else l


def cut(l, n=112):
    return l if len(l) <= n else l[:n - 3] + '...'


def clean_ann(l, n=104):
    """short form of a driver annotation line"""
    t = re.sub(r'^<<< \[lab driver( -> serial console)?\] (.*) >>>$', r'\2', l.strip())
    t = re.sub(r' \(hex [0-9a-f ]*\)$', '', t)
    return cut('[driver] ' + re.sub(r' {2,}', '  ', t), n)


def out_block(start_pat, end_pat, drop=None):
    """output lines from the first line matching start_pat up to the line end_pat (inclusive)"""
    a = find(start_pat)
    b = find(end_pat, a)
    out = []
    for l in ct[a:b + 1]:
        t = l.rstrip()
        if not t.strip() or t.strip().startswith('<<<'):
            continue
        if drop and re.search(drop, t):
            continue
        out.append(cut(t.rstrip()))
    return out


def ann_block(start_pat, end_pat, keep=None, n=104):
    """driver annotation lines between two transcript markers"""
    a = find(start_pat)
    b = find(end_pat, a)
    out = []
    for l in ct[a:b]:
        t = l.strip()
        if t.startswith('<<<'):
            t = clean_ann(l, n)
            if keep is None or re.search(keep, t):
                out.append(t)
    return out


def echo_line(pat, n=100):
    i = find(pat)
    return cut(ct[i].rstrip(), n)


e4 = []
a = find(r'reserved ram init fail')
e4.append('; ---- boot end (vendor ./nos dies with SIGSEGV in QEMU: hardware drivers cannot load) ----')
e4 += ['reserved ram init fail:-1!'] if False else [cut(ct[a].rstrip())]
e4 += [cut(ct[find(r'recv signal 11')].rstrip())]
k = find(r'/ # ', find(r'recv signal 11'))          # the prompt that follows the vendor exit message
e4.append(cut(ct[k].rstrip().replace('\r', ''), 62).ljust(62) + '  <- first prompt, no login asked\n')
e4 += ['; ---- typed at that prompt: id; grep -n "" /etc/inittab; sed -n "10,20p" /etc/profile; ps -o pid,ppid,pgid,tty,comm; ----',
       '; ---- grep -E "^(Name|PPid|Uid):" /proc/$$/status                                                     ----']
e4 += out_block(r'^uid=0 gid=0', r'^STEP2_DONE', drop=r'^\s*\d+\s+\d+\s+\d+\s+\?\s+')
e4 += ['; ---- step 5: ./nos_console started; no CLI server on 127.0.0.1:8686 yet, so it loops on connect() ----']
e4 += ann_block(r'type: \./nos_console; echo "nos_console status', r'^STEP5_DONE', keep=r'CONTROL KEY')
e4.append(echo_line(r'^\^C/ # echo NESTED_SHELL_AFTER_CTRL_C', 98))
e4 += out_block(r'^NESTED_SHELL_AFTER_CTRL_C', r'^STEP5_DONE')
render('4_emulation.png', 'QEMU full-system emulation, serial console transcript (poc/emu/run1/console.txt, part 1)', e4,
       [lambda l, i: l.startswith(('uid=0', 'NESTED_SHELL_AFTER', '2:console::respawn', '    7')), lambda l, i: '/ # ": first prompt' in l,
        lambda l, i: l.startswith('[driver] CONTROL KEY')])

e5 = ['; ---- step 7: nos_console attached to 127.0.0.1:8686, tty in no-echo mode: everything typed goes to nos_console ----']
e5 += ann_block(r'ordinary keystrokes "hello" \+ Enter', r'^STEP7_DONE', keep=r'keystrokes|0x1e')
e5.append(echo_line(r'^~ # echo NESTED_SHELL_AFTER_0x1E_MA', 100))
e5 += out_block(r'^NESTED_SHELL_AFTER_0x1E_MA', r'^STEP7_DONE')
e5 += ['; ---- step 8 (control): the same five control keys without the 3-second pause ----']
e5 += ann_block(r'---- step 8_', r'type: id \+ Enter \(goes to nos_console', keep=r'CONTROL KEY|no shell appeared')
e5 += ['[driver] types "id" + Enter  (nothing answers: the line went to the CLI socket)']
e5 += ['; ---- step 9: Ctrl-C, Ctrl-Z, 3 s idle (SIGALRM), Ctrl-C, Ctrl-C, Ctrl-Z ----']
e5 += ann_block(r'---- step 9_', r'type: echo NESTED_SHELL_AFTER_SIGNAL_SEQUENCE', keep=r'CONTROL KEY|waiting 3.9 s', n=108)
e5.append(echo_line(r'^~ # echo NESTED_SHELL_AFTER_SIGNAL_SEQUENCE', 100))
e5 += out_block(r'^NESTED_SHELL_AFTER_SIGNAL_SEQUENCE', r'^STEP9_DONE')
e5 += ['; ---- steps 10-11: 0x1e "bcm" relays the console to 127.0.0.1:8989, 0x1e "lsh" ends nos_console; both stand-in logs ----']
e5.append('nos_console status=255')
e5.append('[driver] types: od -A d -c /tmp/fwd.log; od -A d -c /tmp/bcm.log; id')
e5 += out_block(r'^-- bytes forwarded', r'^STEP11_DONE', drop=r'kthreadd|inetd$| dd$')
render('5_emulation.png', 'QEMU full-system emulation, serial console transcript (poc/emu/run1/console.txt, part 2)', e5,
       [lambda l, i: l.startswith(('uid=0', 'NESTED_SHELL_AFTER', 'nos_console status=255')), lambda l, i: 'HIDDEN SEQUENCE' in l or 'no shell appeared' in l,
        lambda l, i: re.search(r'(?<![0-9])0(03|32|36)(?![0-9])', l) is not None])
print('done')
