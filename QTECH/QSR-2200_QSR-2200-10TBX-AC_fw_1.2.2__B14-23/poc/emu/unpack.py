#!/usr/bin/env python3
"""Stdlib-only unpacker for QTECH QSR-2200-10TBX-AC 1.2.2 (B14-23).

Layers: zip -> POSIX tar (.bin) -> members Image / dtb / bootloader / METAINFO / OPTMETA.
`Image` is an ARM64 kernel wrapped in a zimg container (gzip at the offset stored at +8);
the built-in initramfs is one XZ stream inside the decompressed kernel (newc CPIO).
METAINFO = [u32 BE json length][JSON][u32 BE CRC-32 of the JSON]  (keyless framing).

usage: python3 -I unpack.py <firmware.zip> <work_dir>

Writes (all below <work_dir>):
  payload/{Image,dtb,bootloader,METAINFO,OPTMETA}   tar members, untouched
  kernel.Image                                      zimg/gzip-unwrapped kernel
  initramfs.xz, root.cpio                           embedded initramfs (cpio used as QEMU -initrd base)
  rootfs/                                           CPIO extracted (device nodes skipped) for static analysis
  unpack_report.txt                                 hashes and offsets
"""
import hashlib
import io
import json
import lzma
import os
import stat
import struct
import sys
import tarfile
import zipfile
import zlib
from pathlib import Path, PurePosixPath


def _digest(path, alg):
    h = hashlib.new(alg)
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def sha256(path):
    return _digest(path, 'sha256')


def md5(path):
    return _digest(path, 'md5')


def extract_newc(raw, root):
    """Extract a newc CPIO archive with a defensive parser (no device nodes)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    real_root = str(root.resolve())
    i = 0
    entries = 0
    skipped_dev = 0
    symlinks = []
    hardlinked_inodes = set()

    def safe_target(name):
        p = PurePosixPath(name)
        if p.is_absolute() or '..' in p.parts:
            raise ValueError('unsafe path in cpio: %r' % name)
        return root.joinpath(*p.parts)

    while raw[i:i + 6] == b'070701':
        h = [int(raw[i + j:i + j + 8], 16) for j in range(6, 110, 8)]
        (ino, mode, uid, gid, nlink, mtime, filesize, _dmaj, _dmin,
         _rmaj, _rmin, namesize, _chksum) = h
        name = raw[i + 110:i + 109 + namesize].decode('utf-8', 'surrogateescape')
        if name == 'TRAILER!!!':
            break
        data_off = (i + 110 + namesize + 3) & ~3
        data = raw[data_off:data_off + filesize]
        i = (data_off + filesize + 3) & ~3
        rel = name.lstrip('./')
        if not rel or rel == '.':
            continue
        entries += 1
        target = safe_target(rel)
        ftype = mode & 0o170000
        if ftype == stat.S_IFDIR:
            os.makedirs(target, exist_ok=True)
        elif ftype == stat.S_IFREG:
            target.parent.mkdir(parents=True, exist_ok=True)
            # refuse to write through a symlink planted as a parent directory
            rp = os.path.realpath(target.parent)
            if rp != real_root and not rp.startswith(real_root + '/'):
                raise ValueError('parent escapes rootfs: %r' % name)
            if nlink > 1 and ino in hardlinked_inodes and target.exists():
                continue  # sibling hard-link name, content already written
            with open(target, 'wb') as f:
                f.write(data)
            if nlink > 1:
                hardlinked_inodes.add(ino)
            os.chmod(target, mode & 0o7777)
        elif ftype == stat.S_IFLNK:
            symlinks.append((rel, data.decode('utf-8', 'surrogateescape')))
        else:
            skipped_dev += 1
    else:
        raise ValueError('not a newc cpio / truncated')
    # symlinks last, and only after every regular file has been written
    for name, dest in symlinks:
        target = safe_target(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            target.unlink()
        os.symlink(dest, target)
    return entries, len(symlinks), skipped_dev


def main():
    fw = Path(sys.argv[1])
    work = Path(sys.argv[2])
    payload = work / 'payload'
    payload.mkdir(parents=True, exist_ok=True)
    out = []

    def say(*a):
        line = ' '.join(str(x) for x in a)
        print(line)
        out.append(line)

    say('firmware', fw, 'size', fw.stat().st_size, 'sha256', sha256(fw))
    zf = zipfile.ZipFile(fw)
    names = zf.namelist()
    say('zip members', names)
    bins = [n for n in names if n.endswith('.bin')]
    assert len(bins) == 1, bins
    bin_bytes = zf.read(bins[0])
    say('.bin size', len(bin_bytes), 'sha256', hashlib.sha256(bin_bytes).hexdigest())
    (work / 'firmware.bin').write_bytes(bin_bytes)
    tf = tarfile.open(fileobj=io.BytesIO(bin_bytes))
    for m in tf.getmembers():
        say('tar member %-14s size=%-9d mode=%s owner=%s' % (m.name, m.size, oct(m.mode), m.uname))
        if m.isfile():
            (payload / PurePosixPath(m.name).name).write_bytes(tf.extractfile(m).read())

    # METAINFO is not plain JSON: [u32 BE json length][JSON][u32 BE CRC-32 of the JSON]
    meta_raw = (payload / 'METAINFO').read_bytes()
    mlen = struct.unpack('>I', meta_raw[:4])[0]
    body = meta_raw[4:4 + mlen]
    mcrc = struct.unpack('>I', meta_raw[4 + mlen:8 + mlen])[0]
    meta = json.loads(body.decode())
    say('METAINFO', json.dumps(meta))
    say('METAINFO framing: total %d bytes = u32be length %d + json %d + u32be crc32 0x%08x; '
        'crc32(json) recomputed 0x%08x; header prefix %s' % (
            len(meta_raw), mlen, len(body), mcrc, zlib.crc32(body) & 0xffffffff,
            meta_raw[:4].hex()))
    opt_raw = (payload / 'OPTMETA').read_bytes()
    say('OPTMETA', opt_raw.decode().strip(), '| raw length', len(opt_raw))
    by_name = {p.name.lower(): p for p in payload.iterdir()}
    for ent in meta['files']:
        p = by_name[ent['type'].lower()]
        got = md5(p)
        say('manifest entry %-10s file=%-10s size=%-9d md5=%s  match=%s  sha256=%s' % (
            ent['type'], p.name, p.stat().st_size, got, got == ent['hash'], sha256(p)))

    # zimg: gzip start (u32 @ +8) and size (u32 @ +12)
    f = (payload / 'Image').read_bytes()
    start, size = struct.unpack_from('<II', f, 8)
    d = zlib.decompress(f[start:start + size], 31)
    (work / 'kernel.Image').write_bytes(d)
    say('zimg start/size', hex(start), size, '-> kernel.Image', len(d), 'sha256', sha256(work / 'kernel.Image'))
    lv = d.find(b'Linux version ')
    say('kernel banner', d[lv:d.find(b'\x00', lv)].decode())
    # the xz magic also occurs by chance inside compressed code: take the stream that unpacks to a cpio
    import re
    raw = None
    for xz_off in [m.start() for m in re.finditer(re.escape(b'\xfd7zXZ\x00'), d)]:
        dec = lzma.LZMADecompressor()
        try:
            cand = dec.decompress(d[xz_off:])
        except lzma.LZMAError:
            continue
        if cand.startswith(b'070701'):
            raw = cand
            break
    assert raw is not None, 'initramfs xz stream not found'
    xz_len = len(d) - xz_off - len(dec.unused_data)
    say('initramfs xz offset', xz_off, 'compressed', xz_len, '-> cpio', len(raw), 'magic', raw[:6])
    (work / 'root.cpio').write_bytes(raw)
    (work / 'initramfs.xz').write_bytes(d[xz_off:xz_off + xz_len])
    n, ns, nd = extract_newc(raw, work / 'rootfs')
    say('rootfs extracted entries', n, 'symlinks', ns, 'device nodes skipped', nd)
    (work / 'unpack_report.txt').write_text('\n'.join(out) + '\n')


if __name__ == '__main__':
    main()
