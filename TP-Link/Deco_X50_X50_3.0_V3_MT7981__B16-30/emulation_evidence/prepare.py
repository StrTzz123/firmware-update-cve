import os, gzip, struct, lzma, shutil
from pathlib import Path
w = Path(os.environ['W'])
fit = (w/'rootfs/vmlinuz').read_bytes()
assert fit[:4] == bytes.fromhex("d00dfeed") and fit[0xc0:0xdb].startswith(b'ARM64 OpenWrt Linux')
n = int.from_bytes(fit[0xe0:0xe4], 'big')
vendor = lzma.decompress(fit[0xe8:0xe8+n], format=lzma.FORMAT_ALONE)
assert vendor[56:60] == b'ARMd'
(w/'Image-vendor').write_bytes(vendor)
img = (w/'vmlinuz-virt').read_bytes()
assert img[4:8]==b'zimg' and img[24:28]==b'gzip'
pos, size = struct.unpack_from('<II',img,8)
kern=gzip.decompress(img[pos:pos+size])
assert kern[56:60]==b'ARMd'
(w/'Image-virt').write_bytes(kern)
for f in [vendor,kern]:
 i=f.find(b'Linux version ')
 print(len(f),f[i:i+180].split(b'\0')[0])
i=vendor.find(b'IKCFG_ST')
if i>=0:
 cfg=gzip.decompress(vendor[i+8:vendor.index(b'IKCFG_ED',i)]).decode()
 print('\n'.join(s for s in cfg.splitlines() if any(x in s for x in ['VIRTIO','PL011','INITRD','SERIAL_8250','ARCH_VIRT','ARCH_MEDIATEK','CMDLINE','DEVTMPFS','ARM_GIC'])))
d=w/'extras/lab'
d.mkdir(parents=True,exist_ok=True)
for f in [w/'alpine/bin/busybox', w/'alpine/lib/ld-musl-aarch64.so.1', *(w/'alpine/lib/modules').rglob('*.ko')]:
 shutil.copy2(f, d/f.name)
