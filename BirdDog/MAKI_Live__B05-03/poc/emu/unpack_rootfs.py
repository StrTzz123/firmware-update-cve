#!/usr/bin/env python3
"""Build a bootable staging tree from BD_MAKI_Live_FW6.1.116.img for the QEMU PoC.

  <workdir>/Image        vendor kernel (uImage payload of the kernel_upg.bin part)
  <workdir>/ram.cpio     vendor initramfs (gzip'd newc cpio embedded in the kernel)
  <workdir>/app.ubi      UBI image of the `customer` volume (mounted as /app on the device)
  <workdir>/rootfs/      ram.cpio unpacked (=> /) + UBI `customer` volume unpacked (=> /app)

Only Python's standard library plus `ubireader_extract_files` (conda env iotverify) is used.
Usage: unpack_rootfs.py <maki.img> <workdir>
"""
import os
import stat
import struct
import subprocess
import sys
import zlib
from pathlib import Path

img, work = Path(sys.argv[1]), Path(sys.argv[2])
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cakj  # noqa: E402

_, _, recs = cakj.records(img)
# the five data records are all called `FlashPart`; upgrade.xml gives their meaning by order
from xml.etree import ElementTree as ET  # noqa: E402
sel = [p.get('SelectFile') for p in ET.fromstring(recs[0][4].decode('gb2312')).findall('Part')]
assert len(sel) == len(recs) - 1
part = dict(zip(sel, recs[1:]))
print('records:', ['upgrade.xml'] + sel)

# locate the uImage inside the kernel_upg.bin part
d = part['kernel_upg.bin'][4]
u = d.index(b'\x27\x05\x19\x56')
size = int.from_bytes(d[u + 12:u + 16], 'big')
kernel = d[u + 64:u + 64 + size]
assert zlib.crc32(kernel) == int.from_bytes(d[u + 24:u + 28], 'big'), 'uImage data CRC mismatch'
(work / 'Image').write_bytes(kernel)
print(f'uImage at part+{u:#x}, kernel {size} bytes (uImage data CRC32 OK)')

g = kernel.index(b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\x03')
gz = zlib.decompressobj(31)
ram = gz.decompress(kernel[g:])
assert gz.eof and ram.startswith(b'070701')
(work / 'ram.cpio').write_bytes(ram)
print(f'initramfs: gzip stream at Image+{g:#x}, expands to {len(ram)} bytes')

# app_upg.ubifs is the 5th record
arec = part['app_upg.ubifs']
a = arec[4]
o = a.index(b'UBI#')
n = a.rindex(b'UBI#') + 131072 - o
(work / 'app.ubi').write_bytes(a[o:o + n])
print(f'UBI image at part+{o:#x}, {n} bytes')


def unpack_newc(cpio, dest):
    pos, count = 0, 0
    while pos < len(cpio):
        assert cpio[pos:pos + 6] == b'070701', f'bad newc header at {pos:#x}'
        f = [int(cpio[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
        mode, filesize, namesize = f[1], f[6], f[11]
        name = cpio[pos + 110:pos + 110 + namesize - 1].decode('latin-1')
        off = pos + 110 + namesize
        off = (off + 3) & ~3
        data = cpio[off:off + filesize]
        pos = (off + filesize + 3) & ~3
        if name == 'TRAILER!!!':
            break
        parts = [p for p in name.split('/') if p not in ('', '.', '..')]
        if not parts:
            continue
        p = dest.joinpath(*parts)
        kind = stat.S_IFMT(mode)
        try:
            if kind == stat.S_IFDIR:
                p.mkdir(parents=True, exist_ok=True)
            elif kind == stat.S_IFLNK:
                p.parent.mkdir(parents=True, exist_ok=True)
                if p.is_symlink() or p.exists():
                    p.unlink()
                os.symlink(data.split(b'\0')[0].decode('latin-1'), p)
            elif kind == stat.S_IFREG:
                p.parent.mkdir(parents=True, exist_ok=True)
                if p.is_symlink():
                    p.unlink()
                p.write_bytes(data)
                p.chmod(0o755 if mode & 0o111 else 0o644)
            else:
                pass  # device nodes / fifos are provided by devtmpfs in the VM
            count += 1
        except OSError as e:
            print('  skipped', name, e)
    print(f'  {count} entries -> {dest}')


rootfs = work / 'rootfs'
rootfs.mkdir(exist_ok=True)
print('unpacking initramfs (=> /)')
unpack_newc(ram, rootfs)

ubi_out = work / 'ubi'
ubi_out.mkdir(exist_ok=True)
env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', HOME=str(work))
r = subprocess.run(['ubireader_extract_files', '-o', str(ubi_out), str(work / 'app.ubi')],
                   capture_output=True, text=True, env=env, cwd=str(work))
print('ubireader_extract_files rc', r.returncode, (r.stdout + r.stderr).strip()[-300:])
cust = ubi_out / '123456789' / 'customer'
assert cust.is_dir(), 'UBI volume `customer` not found'
app = rootfs / 'app'
if app.exists() and not app.is_symlink() and any(app.iterdir()):
    sys.exit('/app already populated in initramfs -- layout assumption broken')
if app.is_symlink() or app.exists():
    app.rmdir() if app.is_dir() else app.unlink()
cust.rename(app)
# ubi_reader exports regular files without execute bits; restore them like the Codex pass did
fixed = 0
for p in app.rglob('*'):
    if p.is_symlink() or not p.is_file():
        continue
    with p.open('rb') as fh:
        magic = fh.read(4)
    if magic == b'\x7fELF' or magic.startswith(b'#!') or p.suffix in ('.sh', '.script'):
        if not p.stat().st_mode & 0o111:
            p.chmod(0o755)
            fixed += 1
print(f'/app staged from UBI volume `customer` ({fixed} files given +x)')
