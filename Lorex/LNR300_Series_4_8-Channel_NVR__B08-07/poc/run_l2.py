#!/usr/bin/env python3
"""B08-07 Level-2 driver: run the entry-patched vendor `hicore` under qemu-arm in a bubblewrap jail.

Usage: run_l2.py <l2 dir> <image> [idx] [--strace] [--rw GUEST_DIR]...
  <l2 dir> must contain jail/lib (vendor uClibc libs), images/, hicore_stub (see make_harness.py).
  --rw GUEST_DIR binds <l2 dir>/rw/<sanitised GUEST_DIR> read-write at GUEST_DIR (the vendor code
  writes the accepted file there).  The root is otherwise a tmpfs, no network, no host files.
"""
import re, shlex, subprocess as sp, sys
from pathlib import Path


def main():
    l2 = Path(sys.argv[1]).resolve()
    image, idx = sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith('--') else None)
    rest = sys.argv[3 + (idx is not None):]
    strace = '--strace' in rest
    rws = [rest[i + 1] for i, a in enumerate(rest) if a == '--rw']
    cmd = ['bwrap', '--unshare-all', '--die-with-parent',
           '--ro-bind', '/usr/bin/qemu-arm', '/usr/bin/qemu-arm',
           '--ro-bind', str(l2 / 'jail/lib'), '/lib',
           '--ro-bind', str(l2 / 'images'), '/images',
           '--ro-bind', str(l2 / 'hicore_stub'), '/hicore_stub',
           '--tmpfs', '/tmp', '--dev', '/dev', '--chdir', '/']
    for g in rws:
        host = l2 / 'rw' / re.sub(r'[^A-Za-z0-9_.-]', '_', g).strip('_')
        host.mkdir(parents=True, exist_ok=True)
        cmd += ['--bind', str(host), g]
    cmd += ['/usr/bin/qemu-arm', '-L', '/'] + (['-strace'] if strace else []) + ['/hicore_stub', '/images/' + image] + ([idx] if idx is not None else [])
    print('+ ' + shlex.join(cmd))
    p = sp.run(cmd, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=120)
    sys.stdout.write(p.stdout.decode('latin1'))
    print('exit=%d' % p.returncode)
    sys.exit(p.returncode if p.returncode >= 0 else 128 - p.returncode)


if __name__ == '__main__':
    main()
