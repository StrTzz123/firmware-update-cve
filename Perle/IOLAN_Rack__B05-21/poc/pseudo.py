#!/usr/bin/env python3
"""B05-21 helper: turn `unsquashfs -ll` output into a mksquashfs -pf definition file.

The firmware rootfs was extracted as an unprivileged user, so the 87 device nodes are missing
and every file is owned by the extracting user.  This writes
  - one `filename c|b mode uid gid major minor` line per device node
  - one `filename m mode uid gid` line per regular file and directory
so that the rebuilt SquashFS keeps the original metadata.
usage: pseudo.py <sqfs_list.txt> <out pseudo.txt>
"""
import sys

src, dst = sys.argv[1], sys.argv[2]
BITS = {'r': 4, 'w': 2, 'x': 1, 's': 1, 't': 1, 'S': 0, 'T': 0, '-': 0}
n_dev = n_own = 0


def parse_mode(perms):
    p = perms[1:10]
    if len(p) != 9:
        return None
    mode = (0o4000 if p[3] in 'sS' else 0) | (0o2000 if p[6] in 'sS' else 0) | (0o1000 if p[8] in 'tT' else 0)
    for i, c in enumerate(p):
        mode += BITS.get(c, 0) << (3 * (2 - i // 3))
    return mode


with open(dst, 'w') as out:
    for line in open(src, encoding='latin1'):
        f = line.split()
        if len(f) < 6:
            continue
        kind, owner, path = line[0], f[1], f[-1]
        if kind not in 'cbd-' or not path.startswith('squashfs-root/'):
            continue
        rel = path[len('squashfs-root/'):]
        mode = parse_mode(f[0])
        if not rel or mode is None:
            continue
        uid_s, gid_s = owner.split('/')
        uid = int(uid_s) if uid_s.isdigit() else 0
        gid = int(gid_s) if gid_s.isdigit() else 0
        if kind in 'cb':
            if rel.startswith('dev/'):
                # "10, 70" (space after comma) or "10,200" (no space for major >= 100)
                major, _, minor = f[2].partition(',')
                minor = minor or f[3]
                out.write('%s %s %04o %d %d %s %s\n' % (rel, kind, mode, uid, gid, major, minor))
                n_dev += 1
        else:
            out.write('%s m %04o %d %d\n' % (rel, mode, uid, gid))
            n_own += 1
print('pseudo definitions: %d device nodes, %d ownership/mode entries -> %s' % (n_dev, n_own, dst))
