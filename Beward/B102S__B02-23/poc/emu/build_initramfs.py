#!/usr/bin/env python3
"""Build the Linux initramfs used for the B02-23 full-system QEMU emulation.

The update ZIP (FW_BEWARD_3.1.0.0.3.18.zip) is a partial ("lite") update: it has no dynamic
loader, no shared libraries, no /bin/sh and no /usr/run.  The guest therefore needs a small
compatibility overlay next to the unmodified vendor files:

    /lib/ld-uClibc.so.0, /lib/libuClibc-*, libgcc_s, libpthread, librt   (OpenWrt 15.05.1 kirkwood)
    /usr/lib/libssl.so.1.0.0, libcrypto.so.1.0.0, libz.so*               (same)
    /lab/busybox                                                              (Debian static, helpers only)
    /lab/virtio_*.ko, failover.ko, net_failover.ko                            (Debian armmp kernel modules)
    /init -> bin/busybox, /bin/sh -> busybox, /etc/inittab, /lab/boot, /usr/run  (poc/emu/guest/)
    /lab/bin/reboot, /sbin/reboot  -> shim that logs the reboot request instead of rebooting

Nothing of the vendor payload is modified (ix3000, device_service, busybox, rcS are byte-identical
to the .udx records, see unpack_udx.py).

Usage:
  python3 build_initramfs.py --rootfs <dir from unpack_udx.py> --pkgs <dir with the 7 packages> \
      --kmod-dir ~/datasets/kernels/arm_virt/modules --lab poc/emu/guest --out virt.cpio.gz
"""
import argparse
import gzip
import hashlib
import io
import os
import pathlib
import posixpath
import subprocess
import tarfile

MODULES = ['virtio_mmio', 'failover', 'net_failover', 'virtio_net', 'virtio_console']


def ar_members(raw):
    """Members of a Debian package: `ar` archives (.deb) or gzip tarballs (OpenWrt .ipk)."""
    out = {}
    if raw[:8] == b'!<arch>\n':
        pos = 8
        while pos + 60 <= len(raw):
            name = raw[pos:pos + 16].decode('ascii').strip().rstrip('/')
            size = int(raw[pos + 48:pos + 58])
            out[name] = raw[pos + 60:pos + 60 + size]
            pos += 60 + size + (size & 1)
    else:
        with tarfile.open(fileobj=io.BytesIO(raw), mode='r:*') as tf:
            for m in tf:
                if m.isfile():
                    out[m.name.lstrip('./')] = tf.extractfile(m).read()
    return out


def add_pkg(entries, raw, only=None, remap=None):
    """Add the data.tar members of an .ipk/.deb to <entries> ({guest path: (kind, payload, mode)}).

    only:  restrict to these member names ("bin/busybox"), remap: new guest path for that member.
    """
    members = ar_members(raw)
    name = next(n for n in members if n.startswith('data.tar'))
    data = members[name]
    if name.endswith('.xz'):
        data = subprocess.run(['xz', '-dc'], input=data, stdout=subprocess.PIPE, check=True).stdout
    n = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as tf:
        for m in tf:
            if only is not None and m.name.lstrip('./') not in only:
                continue
            parts = [p for p in m.name.split('/') if p not in ('', '.')]
            if not remap and not parts:
                continue
            path = remap if remap else '/' + posixpath.join(*parts)
            if m.isdir():
                entries[path] = ('dir', None, 0o40755)
            elif m.issym():
                entries[path] = ('lnk', m.linkname, 0o120777)
            elif m.isfile():
                entries[path] = ('reg', tf.extractfile(m).read(), 0o100000 | (0o755 if not m.mode & 0o111 and path.endswith('.so') and '.so.' not in path else m.mode & 0o777))
            else:
                raise ValueError('unsupported member %s (%s)' % (m.name, m.type))
            n += 1
    return n


def cpio_newc(entries, out_path):
    """Write <entries> ({guest path: (kind, payload, mode)}) as gzip-compressed "newc" cpio."""
    blob = bytearray()
    ino = 100

    def rec(name, mode, data=b'', nlink=1, rmaj=0, rmin=0):
        nonlocal ino
        ino += 1
        name_b = name.encode('ascii') + b'\0'
        hdr = b'070701' + b''.join(b'%08X' % x for x in (
            ino, mode, 0, 0, nlink, 0, len(data), 0, 0, rmaj, rmin, len(name_b), 0))
        blob.extend(hdr)
        blob.extend(name_b)
        blob.extend(b'\0' * (-(len(hdr) + len(name_b)) % 4))
        blob.extend(data)
        blob.extend(b'\0' * (-len(data) % 4))

    nlink = {}
    for path in entries:
        parent = posixpath.dirname(path)
        while parent and parent != '/':
            nlink[parent] = nlink.get(parent, 0) + 1
            parent = posixpath.dirname(parent)
    for path in sorted(entries):
        kind, payload, mode, *dev = entries[path]
        if kind == 'dir':
            rec(path, mode, nlink=2 + nlink.get(path, 0))
        elif kind == 'reg':
            rec(path, mode, payload)
        elif kind == 'lnk':
            rec(path, mode, payload.encode('ascii'))
        elif kind == 'chr':
            rec(path, mode, nlink=1, rmaj=dev[0], rmin=dev[1])
        else:
            raise ValueError(kind)
    rec('TRAILER!!!', 0, nlink=1)
    with gzip.GzipFile(out_path, 'wb', compresslevel=6, mtime=0) as gz:
        gz.write(blob)
    return len(blob)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rootfs', required=True, type=pathlib.Path)
    ap.add_argument('--pkgs', required=True, type=pathlib.Path)
    ap.add_argument('--kmod-dir', required=True, type=pathlib.Path)
    ap.add_argument('--lab', required=True, type=pathlib.Path)
    ap.add_argument('--out', required=True, type=pathlib.Path)
    a = ap.parse_args()

    entries = {}
    put = lambda path, kind, payload, mode, *dev: entries.__setitem__(path, (kind, payload, mode, *dev))  # noqa: E731

    # 1) vendor files exactly as extracted from the .udx records (+ inner tars staged for inspection)
    n_vendor = 0
    for src in sorted(p for p in a.rootfs.rglob('*')):
        rel = '/' + src.relative_to(a.rootfs).as_posix()
        if src.is_symlink():
            put(rel, 'lnk', os.readlink(src), 0o120777)
        elif src.is_dir():
            put(rel, 'dir', None, 0o40755)
        elif src.is_file():
            put(rel, 'reg', src.read_bytes(), 0o100000 | (src.stat().st_mode & 0o777))
            n_vendor += 1
    for d in ('/proc', '/sys', '/dev', '/dev/pts', '/tmp', '/run', '/var/run', '/var/log', '/config',
              '/config/param', '/config/onvif', '/myapp', '/root', '/lab', '/lab/bin', '/syslog', '/dev/misc'):
        put(d, 'dir', None, 0o40755)
    put('/dev/console', 'chr', None, 0o020600, 5, 1)
    put('/dev/null', 'chr', None, 0o020666, 1, 3)

    # 2) runtime libraries from the pinned packages (vendor /bin/busybox is NOT replaced)
    n_lib = 0
    for pkg in sorted(a.pkgs.iterdir()):
        if pkg.name == 'bb.deb':
            n_lib += add_pkg(entries, pkg.read_bytes(), only={'bin/busybox'}, remap='/lab/busybox')
        elif pkg.suffix == '.ipk':
            n_lib += add_pkg(entries, pkg.read_bytes())
    for name in MODULES:
        put('/lab/%s.ko' % name, 'reg', (a.kmod_dir / (name + '.ko')).read_bytes(), 0o100644)

    # 3) lab overlay: poc/emu/guest/<guest path> is copied to <guest path> (scripts stay reviewable)
    n_lab = 0
    for src in sorted(p for p in a.lab.rglob('*') if p.is_file()):
        put('/' + src.relative_to(a.lab).as_posix(), 'reg', src.read_bytes(), 0o100755)
        n_lab += 1
    put('/init', 'lnk', 'bin/busybox', 0o120777)
    put('/bin/sh', 'lnk', 'busybox', 0o120777)

    total = cpio_newc(entries, a.out)
    print('initramfs %s: %d entries (%d vendor files, %d runtime-package members, %d lab files), %d bytes raw, %d bytes gz'
          % (a.out, len(entries), n_vendor, n_lib, n_lab, total, a.out.stat().st_size))
    for p in ('/init', '/bin/sh', '/etc/inittab', '/lab/boot', '/usr/run', '/lab/bin/reboot', '/sbin/reboot',
              '/lab/busybox', '/lib/ld-uClibc.so.0', '/bin/busybox', '/lib/libc.so.0', '/usr/lib/libcrypto.so.1.0.0',
              '/myapp/ix3000', '/usr/ix3000.tar', '/web/en/sysupgrade.asp'):
        e = entries.get(p)
        if e is None:
            print('  %-28s MISSING' % p)
        elif e[0] == 'reg':
            print('  %-28s file %8d  sha256 %s' % (p, len(e[1]), hashlib.sha256(e[1]).hexdigest()[:16]))
        else:
            print('  %-28s %s %s' % (p, e[0], e[1] if e[0] == 'lnk' else ''))


if __name__ == '__main__':
    main()
