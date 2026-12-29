#!/usr/bin/env python3
"""Read the x86 boot image's built-in kernel and initramfs, without executing either."""
import os, re, struct, zlib
from pathlib import Path
w=Path(os.environ['W'])
d=(w/'fw/linux').read_bytes()
o=(d[497]+1)*512+struct.unpack_from('<I',d,0x248)[0]
k=zlib.decompress(d[o:],31)
assert k.startswith(b'\x7fELF')
(w/'vmlinux').write_bytes(k)
conf=zlib.decompress(k[k.index(b'IKCFG_ST')+8:],31).decode()
for line in conf.splitlines():
    if re.match('CONFIG_(X86_64|BLK_DEV_INITRD|SATA_AHCI|BLK_DEV_SD|EXT4_FS|OVERLAY_FS|SQUASHFS|SQUASHFS_ZSTD|SERIAL_8250_CONSOLE|IGB|EFI_PARTITION|MSDOS_PARTITION)=',line):
        print(line)
for m in re.finditer(b'\x1f\x8b\x08', k):
    try: c=zlib.decompress(k[m.start():],31)
    except zlib.error: continue
    if c.startswith(b'070701') and b'init.cfg\x00' in c:
        (w/'inner.cpio').write_bytes(c)
        print('embedded cpio offset in vmlinux =',m.start())
        break
else: raise ValueError("built-in initramfs missing")
