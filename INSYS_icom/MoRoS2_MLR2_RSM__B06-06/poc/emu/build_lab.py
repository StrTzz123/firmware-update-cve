#!/usr/bin/env python3
"""Assemble the lab directory consumed by run_poc_vm.py from the vendor update ZIP (stdlib only).

usage: python3 -I build_lab.py --zip <Update_*.zip> --kernel <zImage-lab> --busybox <static armel busybox>
                              --data <unsquashed data partition> --lab <out dir>
"""
import argparse, gzip, lzma, os, shutil, struct, zipfile, zlib
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--zip', required=True)
ap.add_argument('--kernel', required=True)
ap.add_argument('--busybox', required=True)
ap.add_argument('--data', required=True)
ap.add_argument('--lab', required=True)
a = ap.parse_args()
lab = Path(a.lab)
(lab / 'flash/lab').mkdir(parents=True, exist_ok=True)

with zipfile.ZipFile(a.zip) as z:
    system = z.read('system_MoRoS_2.12.22')
    data = z.read('data_MoRoS_2.12.22')[64:]          # strip the 64-byte uImage header
kernel = gzip.decompress(system[64:])                  # 4,984,864 byte ARM zImage with built-in initramfs
off = 0x336668                                         # the valid XZ stream (0x2e188c is a corrupt one)
cpio = lzma.LZMADecompressor().decompress(kernel[off:])
assert cpio.startswith(b'070701') and data.startswith(b'hsqs')
(lab / 'initramfs.cpio').write_bytes(cpio)
(lab / 'flash/lab/system.uimg').write_bytes(system)
(lab / 'flash/lab/data.sq').write_bytes(data)
env = b'ethaddr=52:54:00:06:06:01\0eth1addr=52:54:00:06:06:02\0\0'.ljust(65532, b'\0')
(lab / 'flash/lab/env.bin').write_bytes(struct.pack('<I', zlib.crc32(env)) + env)
shutil.copy(a.kernel, lab / 'zImage')
shutil.copy(a.busybox, lab / 'flash/lab/busybox')
os.chmod(lab / 'flash/lab/busybox', 0o755)
here = Path(__file__).resolve().parent
shutil.copy(here / 'init-lab.sh', lab / 'flash/init-lab')
shutil.copy(here / 'observe.sh', lab / 'flash/lab/observe')
os.chmod(lab / 'flash/init-lab', 0o755)
os.chmod(lab / 'flash/lab/observe', 0o755)
if (lab / 'data').exists():
    shutil.rmtree(lab / 'data')
shutil.copytree(a.data, lab / 'data', symlinks=True)
print('lab ready:', lab)
for p in sorted(lab.rglob('*')):
    if p.is_file() and 'data' not in p.relative_to(lab).parts[:1]:
        print('  %-28s %9d' % (p.relative_to(lab), p.stat().st_size))
print('  %-28s %9d files' % ('data/', sum(1 for p in (lab / 'data').rglob('*') if p.is_file())))
