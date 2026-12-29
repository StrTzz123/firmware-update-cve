#!/usr/bin/env python3
"""Build a newc initramfs for the B16-23 QEMU Malta guest from the extracted
firmware layers, preserving the original modes/uid/gid (taken from
`unsquashfs -lln` listings) and re-creating /dev/console (5,1) inside the
archive only.  Adapted from the Codex pass (emulation_evidence/mkinit.py).

usage: python -I mkinitramfs.py <workdir> <out.cpio.gz> [--add GUESTPATH=HOSTFILE[:MODE]]...
  <workdir>/fs-<offset>/          extracted layers (unsquashfs -d)
  <workdir>/<offset>.ls           `unsquashfs -lln -o <offset>` listings
  <workdir>/inittab_extra.txt     line appended to inittab after the rcS sysinit line (optional)
  <workdir>/init                  /init for the guest (optional)
No network is configured (QEMU -nic none): the PoC runs on the serial console.
"""
import gzip, os, stat, struct, sys

W = sys.argv[1]
out = sys.argv[2]
adds = [a.split('=', 1) for a in sys.argv[3:] if a.startswith('--add=')]
# 2037325 = base system, 6989535 = application (switch_app), 11384652 = web UI, 11921348 = custom web UI
offsets = [2037325, 6989535, 11384652, 11921348]
entries = {}
for offset in offsets:
    fs = os.path.join(W, 'fs-%d' % offset)
    for line in open(os.path.join(W, '%d.ls' % offset)).read().splitlines():
        head, sep, name = line.partition(' squashfs-root')
        if not sep or not name:
            continue
        name = name.split(' -> ')[0].lstrip('/')
        assert '..' not in name.split('/')
        f = os.path.join(fs, name)
        mode, owner, *rest = head.split()
        uid, gid = map(int, owner.split('/'))
        bits = {'-': stat.S_IFREG, 'c': stat.S_IFCHR, 'd': stat.S_IFDIR, 'l': stat.S_IFLNK}[mode[0]]
        for i, c in enumerate(mode[1:]):
            if c in 'rwxts':
                bits |= 1 << (8 - i)
        if mode[3] in 'sS':
            bits |= stat.S_ISUID
        if mode[6] in 'sS':
            bits |= stat.S_ISGID
        if mode[9] in 'tT':
            bits |= stat.S_ISVTX
        if stat.S_ISCHR(bits):
            assert name == 'dev/console' and rest[:2] == ['5,', '1']
            data = b''
        elif stat.S_ISLNK(bits):
            data = os.fsencode(os.readlink(f))
        elif stat.S_ISDIR(bits):
            data = b''
        else:
            data = open(f, 'rb').read()
            assert len(data) == int(rest[0]), name
        entries[name] = [bits, uid, gid, data]


def add(name, data, mode=0o100755):
    # the kernel's cpio unpacker does not create missing parent directories
    parent = name.rstrip('/').rsplit('/', 1)[0] if '/' in name else ''
    while parent and parent not in entries:
        entries[parent] = [0o040755, 0, 0, b'']
        parent = parent.rsplit('/', 1)[0] if '/' in parent else ''
    entries.setdefault(name, [mode, 0, 0, data])
    if name in entries:
        entries[name][3] = data
        if mode is not None:
            entries[name][0] = mode | stat.S_IFREG if not (mode & 0o170000) else mode


for spec in adds:
    gp, hf = spec[1].split('=', 1)
    mode = 0o100755
    if ':' in hf:
        hf, m = hf.rsplit(':', 1)
        mode = int(m, 8)
    add(gp.lstrip('/'), open(hf, 'rb').read(), mode)

tab = os.path.join(W, 'inittab_extra.txt')
if os.path.exists(tab):
    mode, u, g, table = entries['etc/inittab']
    marker = b'::sysinit:/etc/init.d/rcS'
    assert table.count(marker) == 1
    extra = open(tab, 'rb').read().strip()
    entries['etc/inittab'] = [mode, u, g, table.replace(marker, marker + b'\n' + extra)]
init = os.path.join(W, 'init')
if os.path.exists(init):
    add('init', open(init, 'rb').read())
entries['TRAILER!!!'] = [0, 0, 0, b'']

n = 0
with gzip.GzipFile(filename=out, mode='wb', compresslevel=3, mtime=0) as o:
    for name, (bits, u, g, data) in entries.items():
        n += 1
        path = os.fsencode(name) + b'\0'
        maj, minr = (5, 1) if name == 'dev/console' else (0, 0)
        fields = (n, bits, u, g, 2 if stat.S_ISDIR(bits) else 1, 0, len(data), 0, 0, maj, minr, len(path), 0)
        h = b'070701' + b''.join(b'%08x' % i for i in fields) + path
        o.write(h + b'\0' * (-len(h) % 4) + data + b'\0' * (-len(data) % 4))
    o.write(b'\0' * (-o.tell() % 512))
print('wrote %s: %d entries, %d bytes (uncompressed payload)' % (out, n - 1, sum(len(e[3]) for e in entries.values())))
