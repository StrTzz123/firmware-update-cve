#!/usr/bin/env python3
"""Restore modes and symlinks after `7z x` (p7zip 16.02 drops the SquashFS permission bits and
extracts symlinks as small files containing the target path).

usage: python3 -I fixup_7z.py <extracted_rootfs> <listing from `7z l -slt`>
"""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
items = Path(sys.argv[2]).read_text(errors='latin1').split('----------\n', 1)[1].strip().split('\n\n')
n = 0
for item in items:
    d = dict(line.split(' = ', 1) for line in item.splitlines() if ' = ' in line)
    mode = d['Mode']
    f = root / d['Path']
    assert root == f or root in f.parents, d['Path']
    if not (f.exists() or f.is_symlink()):
        continue
    n += 1
    if mode[0] == 'l':
        target = f.read_text()
        f.unlink()
        f.symlink_to(target)
    elif mode[0] in 'bc':
        # device nodes are recreated by the guest kernel's devtmpfs
        assert (root / 'dev') in f.parents and f.stat().st_size == 0, d['Path']
        f.unlink()
    else:
        f.chmod(int(''.join('0' if a == '-' else '1' for a in mode[1:]), 2))
print('entries processed', n)
