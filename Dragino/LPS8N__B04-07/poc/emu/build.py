#!/usr/bin/env python3
"""Build the lab initramfs for the B04-07 full-system emulation.

Contents: the vendor rootfs exactly as extracted (no file edited) + kernel modules of the
Debian 4.19.0-21-4kc-malta kernel (bridge / PCnet32 / netfilter needed by the vendor init
scripts) + three lab hooks (/lab/start, /lab/poc, two S99 scripts) + the forged image.
The newc archive is written directly so that device nodes can be synthesised without root.

Usage: build.py --rootfs DIR --modules DIR --lab DIR --work DIR
       (--modules is the unpacked linux-image-4.19.0-21-4kc-malta Debian package)
"""
import argparse, os, random, stat
from pathlib import Path

RELEASE = '4.19.0-21-4kc-malta'

def forge(path):
    """Attacker-controlled 'firmware': the only thing the vendor check looks at is bytes 0-1 (27 05)."""
    rng = random.Random(0xB0407)
    body = rng.randbytes(65536)
    path.write_bytes(b'\x27\x05\x19\x56' + b'FORGED-B04-07 ' + body)
    return path

def choose_modules(moddir):
    mods = {f.stem.replace('-', '_'): f for f in (moddir / 'lib/modules' / RELEASE / 'kernel').rglob('*.ko')}
    chosen = {}
    def include(name):
        name = name.replace('-', '_')
        if name in chosen or name not in mods:
            return
        deps = re.search(rb'\x00depends=([^\x00]*)', mods[name].read_bytes())
        assert deps, mods[name]
        for dep in deps[1].decode().split(','):
            if dep:
                include(dep)
        chosen[name] = mods[name]
    for key in ['mii', 'pcnet32', 'bridge', 'crc32c_generic', '8021q', 'evdev', 'xt_addrtype',
                'xt_CT', 'xt_pkttype', 'iptable_raw', 'ip6table_raw', 'xt_REDIRECT', 'xt_MASQUERADE',
                'xt_connmark', 'xt_mark', 'xt_tcpudp', 'xt_comment', 'xt_LOG', 'phram']:
        include(key)
    for cfg in sorted((ROOT / 'etc/modules.d').iterdir()):
        if cfg.name.startswith(('ipt-', 'nf', '42-ip6', '49-ipt')):
            for line in cfg.read_text().splitlines():
                if line.strip():
                    include(line.split()[0])
    for name in ['mii', 'pcnet32', 'bridge', 'mtd', 'phram']:
        assert name in chosen, name
    return chosen

import re
ap = argparse.ArgumentParser()
ap.add_argument('--rootfs', required=True)
ap.add_argument('--modules', required=True)
ap.add_argument('--lab', required=True)
ap.add_argument('--work', required=True)
a = ap.parse_args()
ROOT, LAB, WORK = Path(a.rootfs), Path(a.lab), Path(a.work)
chosen = choose_modules(Path(a.modules))
forged = forge(WORK / 'forged.bin')

dest = WORK / 'guest.cpio'
ino = 0
f = dest.open('wb')
def align(n=4):
    f.write(bytes(-f.tell() % n))
def entry(name, mode, data=b'', major=0, minor=0, mtime=0):
    global ino
    ino += 1
    label = os.fsencode(name) + b'\x00'
    fields = (ino, mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, mtime, len(data), 0, 1, major, minor, len(label), 0)
    f.write(b'070701' + ''.join('%08x' % n for n in fields).encode() + label)
    align(); f.write(data); align()

for path in sorted(ROOT.rglob('*')):
    name = str(path.relative_to(ROOT))
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode):
        data = os.fsencode(os.readlink(path))
    elif stat.S_ISREG(st.st_mode):
        data = path.read_bytes()
    elif stat.S_ISDIR(st.st_mode):
        data = b''
    else:
        raise ValueError(name)
    entry(name, st.st_mode, data, mtime=int(st.st_mtime))
for dev, major, minor, mode in [('console', 5, 1, 0o600), ('null', 1, 3, 0o666), ('ttyS1', 4, 65, 0o600)]:
    entry('dev/' + dev, stat.S_IFCHR | mode, major=major, minor=minor)
entry('lab', stat.S_IFDIR | 0o755)
for script in ['start', 'poc']:
    entry('lab/' + script, stat.S_IFREG | 0o755, (LAB / script).read_bytes())
entry('lab/forged.bin', stat.S_IFREG | 0o644, forged.read_bytes())
entry('lib/modules/' + RELEASE, stat.S_IFDIR | 0o755)
for mod in chosen.values():
    entry('lib/modules/' + RELEASE + '/' + mod.name, stat.S_IFREG | 0o644, mod.read_bytes())
entry('etc/rc.d/S99b_lab', stat.S_IFREG | 0o755, (LAB / 'rc-var').read_bytes())
entry('etc/rc.d/S99zz_lab', stat.S_IFREG | 0o755, (LAB / 'rc-end').read_bytes())
entry('TRAILER!!!', 0)
align(512)
f.close()
print('modules:', len(chosen), '| forged image:', len(forged.read_bytes()), 'bytes | initramfs:', dest, dest.stat().st_size, 'bytes')
