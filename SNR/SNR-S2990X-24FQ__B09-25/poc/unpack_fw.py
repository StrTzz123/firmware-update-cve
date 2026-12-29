#!/usr/bin/env python3
"""B09-25 SNR-S2990X-24FQ: unpack the vendor ZIP with the Python standard library only.

ZIP -> <product>_<rev>_7.5.3.2(R0010.0185).img -> "nos.img" header (0x100) -> Broadcom iProc zImage
(0x1d4, 4 bytes before it hold its big-endian length) -> gzip stream at 0x48ec -> Linux "Image"
-> built-in newc CPIO initramfs (first "070701" header) -> rootfs tree, root.cpio, nos.lzma -> nos.

Layout and checks follow the Codex emulation pass (emulation_evidence/unpack.py); this version
takes its paths on the command line and writes only below --work.

usage: unpack_fw.py --zip <release.zip> --work <dir> [--rev R1|R2 ...]
       unpack_fw.py --img <nos.img>    --work <dir> [--rev R1|R2 ...]   (single image, e.g. a forged one)
"""
import argparse, hashlib, lzma, os, re, stat, struct, subprocess, sys, zipfile
from pathlib import Path
import zlib


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zip', help='vendor release ZIP (extracted to <work>/fw first)')
    ap.add_argument('--img', help='a single nos.img file instead of the ZIP (e.g. a forged image)')
    ap.add_argument('--work', required=True)
    ap.add_argument('--rev', nargs='*', default=['R1', 'R2'])
    a = ap.parse_args()
    if not (a.zip or a.img):
        ap.error('--zip or --img is required')
    work = Path(a.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    if a.zip:
        zpath = Path(a.zip).resolve()
        print('zip      ', zpath.name, sha(zpath.read_bytes()))
        with zipfile.ZipFile(zpath) as z:
            for i in z.infolist():
                print('  entry  %-60s %10d' % (i.filename, i.file_size))
            z.extractall(work / 'fw')
    for rev in a.rev:
        if a.img:
            img, = [Path(a.img).resolve()]
        else:
            img, = (work / 'fw').glob('*/SNR-S2990X-24FQ_%s.0_*.img' % rev)
        target = work / rev
        root = target / 'rootfs'
        if (target / 'nos').exists():
            print('### %s already unpacked, skipping' % rev)
            continue
        root.mkdir(parents=True)
        b = img.read_bytes()
        assert b[0x100:0x104] == bytes.fromhex('d00dfeed'), 'FIT magic missing'
        off = 0x1d4
        size = struct.unpack_from('>I', b, off - 8)[0]
        z = b[off:off + size]
        assert z[36:40] == bytes.fromhex('18286f01') and len(z) == struct.unpack_from('<I', z, 44)[0]
        print('\n###', rev, img.name, len(b), sha(b))
        print('header[0:0x100]:', b[:0x20].hex(), repr(b[0x60:0x70]), b[0x80:0xa4].hex())
        (target / 'zImage').write_bytes(z)
        x = zlib.decompress(b[0x48ec:], 31)
        print('gzip @0x48ec -> kernel Image', len(x), sha(x))
        print(x[x.index(b'Linux version '):].split(b'\0', 1)[0].decode())
        for dt in re.finditer(b'\xd0\x0d\xfe\xed', b[off + size:]):
            pos = off + size + dt.start()
            blob = b[pos:pos + struct.unpack_from('>I', b, pos + 4)[0]]
            print('FDT @ %#x len %d %s' % (pos, len(blob), [s.decode() for s in re.findall(rb'[\x20-\x7e]{7,}', blob)[:4]]))
        start = re.search(rb'070701[0-9a-fA-F]{104}\.\x00', x).start()
        archive = x[start:]
        p = 0
        names = []
        while True:
            assert archive[p:p + 6] == b'070701'
            mode, ns = [int(archive[p + j:p + j + 8], 16) for j in (14, 94)]
            size, rmaj, rmin = [int(archive[p + j:p + j + 8], 16) for j in (54, 86, 94)]
            name = archive[p + 110:p + 110 + ns - 1].decode()
            dataoff = (p + 110 + ns + 3) & ~3
            data = archive[dataoff:dataoff + size]
            p = (dataoff + size + 3) & ~3
            if name == 'TRAILER!!!':
                break
            path = root / name
            names.append((name, mode, size))
            if path == root:
                continue
            assert not name.startswith('/') and '..' not in Path(name).parts
            path.parent.mkdir(exist_ok=True, parents=True)
            if stat.S_ISDIR(mode):
                path.mkdir(exist_ok=True)
            elif stat.S_ISREG(mode):
                path.write_bytes(data)
                path.chmod(0o700 if mode & 0o111 else 0o600)
            elif stat.S_ISLNK(mode):
                path.symlink_to(os.fsdecode(data))
        cpio = archive[:p]
        (target / 'root.cpio').write_bytes(cpio)
        files = sum(1 for n in names if stat.S_ISREG(n[1]))
        print('initramfs @%#x: %d entries (%d regular files), root.cpio %d bytes %s' % (start, len(names), files, len(cpio), sha(cpio)))
        nos = lzma.decompress((root / 'nos.lzma').read_bytes(), format=lzma.FORMAT_ALONE)
        (target / 'nos').write_bytes(nos)
        print('nos.lzma -> nos', len(nos), sha(nos))
    return 0


if __name__ == '__main__':
    sys.exit(main())
