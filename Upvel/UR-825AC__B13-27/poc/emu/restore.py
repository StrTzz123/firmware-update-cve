#!/usr/bin/env python3
"""Restore modes and symlinks of a 7z-extracted SquashFS tree (7z stores symlinks as short files).
Adapted from emulation_evidence/restore.py (Codex run).  usage: python3 -I restore.py <workdir>"""
from pathlib import Path
import os, stat, sys, collections
w=Path(sys.argv[1]).resolve()
r=w/'rootfs'
items=[]
for block in (w/'meta').read_text().split('----------\n',1)[1].strip().split('\n\n'):
    t=dict(line.split(' = ',1) for line in block.splitlines() if ' = ' in line)
    if not t: continue
    p=r/t['Path']
    assert not Path(t['Path']).is_absolute() and '..' not in p.parts and p.parent.resolve().is_relative_to(r)
    assert not p.is_symlink() and p.exists(),p
    if not p.is_dir(): assert p.stat().st_size==int(t['Size']),p
    items.append((p,t['Mode']))
print(len(items),collections.Counter(m[0] for p,m in items))
for p,m in items:
    if m[0] in 'cb':
        assert p.is_relative_to(r/'dev') and p.stat().st_size==0
        p.unlink() # device placeholders only (devtmpfs is used in the guest)
    elif m[0]=='l':
        dst=os.fsdecode(p.read_bytes())
        p.unlink()
        p.symlink_to(dst)
    else:
        assert m[0] in 'd-'
        p.chmod(sum((1<<(8-i)) for i,c in enumerate(m[1:]) if c!='-'))
