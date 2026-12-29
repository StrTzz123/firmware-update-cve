#!/usr/bin/env python3
"""Build the guest initramfs (newc cpio) for the B04-08 full-system QEMU boot.

This is the boot recipe of the Codex emulation pass
(cve_reports/Dragino/LG308_LG301__B04-08/emulation_evidence: mkinit.py, modules.sh,
netmodules.py, add-crc.sh) reduced to one script.  The firmware targets an AR71xx
board (Linux 4.9.109, OpenWrt 18.06 "dragino2") whose board kernel cannot run in
QEMU, so the vendor userland is booted with the server's Debian MIPS Malta kernel
(datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta) plus the matching kernel
modules taken from the same Debian package.

Every file of the vendor rootfs is copied byte for byte.  The only additions are:
  * /lib/modules/4.19.0-21-4kc-malta/*.ko          NIC, bridge, netfilter, crc32c modules
  * /lab/start, /lab/observe                      lab init / state sampler (guest/*.sh)
  * /etc/rc.d/S99Z_varcheck, S99b_varcheck, S99zz_observe   (guest/var-check.sh)
  * /dev/console, /dev/null, /dev/ttyS0, /dev/ttyS1         device nodes
No file of the firmware is modified (etc/shadow, etc/config/http.conf, uhttpd,
dropbear and the CGI scripts are the vendor originals).

usage: prepare.py --rootfs DIR --work DIR [--kdir DIR] [--kdeb FILE]
  --rootfs  vendor rootfs extracted from the SquashFS at offset 0x160000 of the image
  --work    output directory: guest.cpio, modules/, kernel.deb, deb/
  --kdir    directory with vmlinux-4.19.0-21-4kc-malta and modules/{mii,pcnet32}.ko
  --kdeb    an already downloaded linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

KVER = '4.19.0-21-4kc-malta'
DEB = 'linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb'
DEB_URL = 'https://archive.debian.org/debian/pool/main/l/linux/' + DEB
DEB_SHA256 = '2866a3f2bd33f43b3619cd10b60a9f730c3dd4384db65ab042feb1c8a521ecfb'
LAB = Path(__file__).resolve().parent / 'guest'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def get_deb(work, kdeb):
    deb = work / 'kernel.deb'
    if kdeb:
        shutil.copyfile(kdeb, deb)
    elif not deb.exists() or sha256(deb) != DEB_SHA256:
        print('downloading', DEB_URL, flush=True)
        subprocess.run(['curl', '-q', '-fsSL', '--retry', '2', '--max-time', '600',
                        DEB_URL, '-o', str(deb)], check=True)
    digest = sha256(deb)
    if digest != DEB_SHA256:
        sys.exit(f'kernel package sha256 mismatch: {digest}')
    print('kernel.deb sha256 ok:', digest)
    return deb


def extract_kernel_tree(deb, work):
    kdir = work / 'deb' / 'lib' / 'modules' / KVER / 'kernel'
    if not kdir.exists():
        kdir.mkdir(parents=True)
        tar = subprocess.Popen(['tar', '-x', '-C', str(work / 'deb'), '--wildcards',
                                '--no-same-owner', f'./lib/modules/{KVER}/kernel/*'],
                               stdin=subprocess.PIPE)
        try:
            subprocess.run(['dpkg-deb', '--fsys-tarfile', str(deb)], stdout=tar.stdin, check=True)
        finally:
            tar.stdin.close()
        if tar.wait() != 0:
            sys.exit('tar failed')
    return kdir


def select_modules(kdir, rootfs, work):
    """Module set of the Codex pass: bridge stack + everything /etc/modules.d lists for
    the firewall + crc32c_generic (needed by libcrc32c -> conntrack; without it the
    forwarded HTTP requests time out, see emulation_evidence/README_run.md)."""
    mods = {p.stem.replace('-', '_'): p for p in kdir.rglob('*.ko')}
    out = work / 'modules'
    out.mkdir(exist_ok=True)
    copied = {}

    def add(name):
        name = name.replace('-', '_')
        if name in copied:
            return
        if name not in mods:
            print('not a separate .ko in 4.19:', name)
            return
        p = mods[name]
        copied[name] = p
        m = re.search(rb'(?:^|\x00)depends=([^\x00]*)', p.read_bytes())
        if m:
            for dep in m[1].decode('ascii').split(','):
                if dep:
                    add(dep)

    for name in ('llc', 'stp', 'bridge'):
        add(name)
    for f in sorted((rootfs / 'etc' / 'modules.d').iterdir()):
        if re.search(r'(?:^|-)ipt(?:ables|6tables)?(?:-|$)|^nf|^42-ip6tables', f.name):
            for line in f.read_text(errors='replace').splitlines():
                if line.strip() and not line.startswith('#'):
                    add(line.split()[0])
    add('crc32c_generic')
    for name, p in sorted(copied.items()):
        shutil.copyfile(p, out / (name + '.ko'))
    return sorted(copied)


def build_cpio(rootfs, work, kdir, modules):
    moddir = 'lib/modules/' + KVER
    archive_path = work / 'guest.cpio'
    seq = 0
    with archive_path.open('wb') as archive:
        def put(name, perm, data=b'', major=0, minor=0, mtime=0):
            nonlocal seq
            seq += 1
            key = os.fsencode(name) + b'\0'
            fields = (seq, perm, 0, 0, 2 if stat.S_ISDIR(perm) else 1, mtime, len(data),
                      0, 0, major, minor, len(key), 0)
            archive.write(b'070701' + b''.join(b'%08x' % f for f in fields) + key)
            archive.write(b'\0' * (-archive.tell() % 4))
            archive.write(data)
            archive.write(b'\0' * (-archive.tell() % 4))

        def add_dir(folder):
            for entry in sorted(folder.iterdir()):
                rel = entry.relative_to(rootfs).as_posix()
                st = entry.lstat()
                if stat.S_ISLNK(st.st_mode):
                    data, kind = os.fsencode(os.readlink(entry)), stat.S_IFLNK
                elif stat.S_ISREG(st.st_mode):
                    data, kind = entry.read_bytes(), stat.S_IFREG
                elif stat.S_ISDIR(st.st_mode):
                    data, kind = b'', stat.S_IFDIR
                else:
                    raise ValueError(rel)
                put(rel, st.st_mode, data, mtime=int(st.st_mtime))
                if kind == stat.S_IFDIR:
                    add_dir(entry)

        # 1) the vendor rootfs, unmodified
        add_dir(rootfs)
        # 2) device nodes that an unprivileged unsquashfs cannot create on the host
        for key, maj, minor in (('console', 5, 1), ('null', 1, 3), ('ttyS0', 4, 64), ('ttyS1', 4, 65)):
            put('dev/' + key, stat.S_IFCHR | 0o600, b'', maj, minor)
        # 3) lab files and kernel modules (added after the rootfs, so they win on collisions)
        put('lab', stat.S_IFDIR | 0o755)
        put(moddir, stat.S_IFDIR | 0o755)
        for m in modules:
            put(moddir + '/' + m + '.ko', stat.S_IFREG | 0o644, (work / 'modules' / (m + '.ko')).read_bytes())
        for name in ('mii', 'pcnet32'):
            put(moddir + '/' + name + '.ko', stat.S_IFREG | 0o644, (kdir / 'modules' / (name + '.ko')).read_bytes())
        hook = (LAB / 'var-check.sh').read_bytes()
        for label in ('S99Z_varcheck', 'S99b_varcheck', 'S99zz_observe'):
            put('etc/rc.d/' + label, stat.S_IFREG | 0o755, hook)
        put('lab/start', stat.S_IFREG | 0o755, (LAB / 'early.sh').read_bytes())
        put('lab/observe', stat.S_IFREG | 0o755, (LAB / 'observe.sh').read_bytes())
        put('TRAILER!!!', 0)
        archive.write(b'\0' * (-archive.tell() % 512))
    return archive_path, seq - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rootfs', required=True, type=Path)
    ap.add_argument('--work', required=True, type=Path)
    ap.add_argument('--kdir', type=Path, default=Path.home() / 'datasets/kernels/mipseb')
    ap.add_argument('--kdeb', type=Path)
    a = ap.parse_args()
    rootfs, work, kdir = a.rootfs.resolve(), a.work.resolve(), a.kdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    for f in ('bin/busybox', 'etc/shadow', 'etc/config/http.conf', 'sbin/init'):
        if not (rootfs / f).exists():
            sys.exit(f'not a vendor rootfs: missing {f}')
    deb = get_deb(work, a.kdeb)
    ktree = extract_kernel_tree(deb, work)
    modules = select_modules(ktree, rootfs, work)
    cpio, entries = build_cpio(rootfs, work, kdir, modules)
    info = dict(guest_cpio=str(cpio), entries=entries, bytes=cpio.stat().st_size,
                sha256=sha256(cpio), kernel_package=DEB, kernel_package_sha256=DEB_SHA256,
                kernel_package_url=DEB_URL, modules=modules,
                nic_modules_from=str(kdir / 'modules'))
    (work / 'prepare.json').write_text(json.dumps(info, indent=2) + '\n')
    print(json.dumps(info, indent=2))


if __name__ == '__main__':
    main()
