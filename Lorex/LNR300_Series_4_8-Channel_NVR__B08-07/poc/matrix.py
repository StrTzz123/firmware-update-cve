#!/usr/bin/env python3
"""B08-07 Level-2 test matrix: run the entry-patched vendor hicore (qemu-arm, bwrap jail) on the
original image and on forged variants, then check what the vendor code wrote to the flash directory.

Usage: matrix.py <scripts dir> <l2 dir>
Writes <l2 dir>/l2_log.txt (full console output of every run) and prints a summary.
"""
import hashlib, shutil, subprocess as sp, sys
from pathlib import Path

START_SH = 9          # index of start.sh in the container table


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    scripts, l2 = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    orig_sh = (l2 / 'x_sh').read_bytes() if (l2 / 'x_sh').exists() else None
    sys.path.insert(0, str(scripts))
    from dav import xor_decode, parse, HDR_LEN
    files = {}

    def payload(img, idx):
        dav = (l2 / 'images' / img).read_bytes()
        ent = parse(xor_decode(dav[:HDR_LEN]))
        off = HDR_LEN + sum(e[1] for e in ent[:idx])
        return dav[off:off + ent[idx][1]], ent[idx][2]

    cases = [
        ('01_orig_header', 'orig.dav', None, []),
        ('02_orig_startsh', 'orig.dav', START_SH, ['/home/hik']),
        ('03_forged_header', 'forged.dav', None, []),
        ('04_forged_startsh', 'forged.dav', START_SH, ['/home/hik']),
        ('05_tampered_stale_sum_startsh', 'tampered_stale_sum.dav', START_SH, ['/home/hik']),
        ('06_badmagic_header', 'badmagic.dav', None, []),
        ('07_baddevdes_header', 'baddevdes.dav', None, []),
    ]
    log = []
    summary = []
    for tag, img, idx, rws in cases:
        rw = l2 / 'rw' / 'home_hik'
        if rw.exists():
            shutil.rmtree(rw)
        cmd = [sys.executable, '-I', str(scripts / 'run_l2.py'), str(l2), img] + ([str(idx)] if idx is not None else [])
        for g in rws:
            cmd += ['--rw', g]
        p = sp.run(cmd, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=180)
        out = p.stdout.decode('latin1')
        out = '\n'.join(l for l in out.split('\n') if not l.startswith('+ '))
        cmd_txt = ' '.join(['$ python3 run_l2.py l2', img] + ([str(idx)] if idx is not None else []) + [a for g in rws for a in ('--rw', g)])
        log.append('%s\n%s\n' % (cmd_txt, out.rstrip('\n')))
        written = sorted(x.name for x in rw.iterdir()) if rw.exists() else []
        verdict = '?'
        if idx is not None:
            data, stored = payload(img, idx)
            calc = sum(data) & 0xFFFFFFFF
            if not written:
                verdict = 'file NOT created'
            else:
                got = (rw / written[0]).read_bytes()
                verdict = '"%s" created by vendor fopen64(), %d bytes; content == payload of %s: %s; backdoor line present: %s' % (
                    written[0], len(got), img, 'YES' if got == data else 'NO', b'chmod 4777 /bin/busybox' in got)
            verdict += '; payload sum=0x%08x stored=0x%08x' % (calc, stored)
        summary.append('%-32s %-26s exit=%-3d %s' % (tag, img, p.returncode, verdict))
    (l2 / 'l2_log.txt').write_text('\n'.join(log) + '\n')
    print('\n'.join(summary))


if __name__ == '__main__':
    main()
