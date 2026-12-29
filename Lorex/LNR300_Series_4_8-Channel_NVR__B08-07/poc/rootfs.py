#!/usr/bin/env python3
"""B08-07: build a rootfs tree from the digicap.dav table entries (no host mount, stdlib only).

Usage: rootfs.py <files_dir> <rootfs_dir>
  rootfs.img  -> gzip -> Minix V1 (30-char names, 1 KiB zones) -> <rootfs_dir>/fs
  hicore.tar.gz / app.tar.gz / webs.tar.gz -> fs/home/app   (as /home/hik/start.sh does)
  dvrCmd.tar.gz -> fs/opt
  start.sh, *.ko, tunnelStart ... -> fs/home/hik
"""
import gzip, io, os, stat, struct, sys, tarfile
from pathlib import Path


def minix_extract(img, root):
    ninodes, nzones, imap, zmap, first, shift, maximum, magic, state = struct.unpack_from('<6HI2H', img, 1024)
    assert (magic, shift) == (0x138f, 0) and len(img) == nzones * 1024, (magic, shift, len(img), nzones)
    print('Minix V1 30-char names, 1 KiB zones: ninodes=%d nzones=%d' % (ninodes, nzones))

    def block(n):
        return img[n * 1024:n * 1024 + 1024] if n else bytes(1024)

    def indirect(n):
        return struct.unpack('<512H', block(n))

    def blocks(z, n):
        yield from z[:7]
        if n > 7:
            yield from indirect(z[7])
        if n > 519:
            for x in indirect(z[8]):
                yield from indirect(x)

    def walk(num, p):
        mode, uid, size, mtime, gid, links, *z = struct.unpack_from('<HHIIBB9H', img, (2 + imap + zmap) * 1024 + (num - 1) * 32)
        n = (size + 1023) // 1024
        data = b''.join(block(b) for i, b in zip(range(n), blocks(z, n)))[:size]
        if stat.S_ISDIR(mode):
            p.mkdir(parents=True, exist_ok=True)
            for child, s in struct.iter_unpack('<H30s', data):
                name = os.fsdecode(s.split(b'\0')[0])
                if child and name not in ('.', '..'):
                    walk(child, p / name)
        elif stat.S_ISREG(mode):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            p.chmod(0o755 if mode & 0o111 else 0o644)
        elif stat.S_ISLNK(mode):
            p.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(os.fsdecode(data), p)
        else:
            print('  device node skipped: %s %d,%d' % (p.relative_to(root), z[0] >> 8, z[0] & 255))

    walk(1, root)


def main():
    files, root = Path(sys.argv[1]), Path(sys.argv[2])
    fs = root / 'fs'
    minix_extract(gzip.decompress((files / 'rootfs.img').read_bytes()), fs)
    hik = fs / 'home/hik'
    hik.mkdir(parents=True, exist_ok=True)
    for name in ('start.sh', 'start_tunnel.sh', 'cmemdrv.ko', 'mcasp.ko', 'lorex_tunnel', 'tunnelStart', 'ntfs-3g', 'vps_logo.bin'):
        (hik / name).write_bytes((files / name).read_bytes())
        (hik / name).chmod(0o755)
    for name, dest in (('hicore.tar.gz', fs / 'home/app'), ('app.tar.gz', fs / 'home/app'), ('webs.tar.gz', fs / 'home/app'), ('dvrCmd.tar.gz', fs / 'opt')):
        with tarfile.open(fileobj=io.BytesIO((files / name).read_bytes()), mode='r:gz') as t:
            t.extractall(dest, filter='data')
    print('rootfs tree at', fs)


if __name__ == '__main__':
    main()
