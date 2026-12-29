#!/usr/bin/env python3
"""B09-01 lab: files the guest PoC stage needs under /lab (packed into the initramfs).
Usage: python3 -I prep_payload.py <forge_dir> <vendor.img> <payload_dir>
  vendor.bin.gz   the original vendor file (gzip level 1 only to save initramfs space)
  forged.bin.gz   forged.bin from forge_md5_image.py
  tail_v6.00 / tail_vX.XX   last 80 bytes of the two version-lock probe images
"""
import gzip, sys
from pathlib import Path

F, fw, P = (Path(a) for a in sys.argv[1:4])
P.mkdir(parents=True, exist_ok=True)
(P / 'vendor.bin.gz').write_bytes(gzip.compress(fw.read_bytes(), compresslevel=1, mtime=0))
(P / 'forged.bin.gz').write_bytes(gzip.compress((F / 'forged.bin').read_bytes(), compresslevel=1, mtime=0))
for n in ('forged_v6.00.bin', 'forged_vX.XX.bin'):
    (P / ('tail_' + n[len('forged_'):-len('.bin')])).write_bytes((F / n).read_bytes()[-80:])
for item in sorted(P.iterdir()):
    print('%-16s %d bytes' % (item.name, item.stat().st_size))
