from pathlib import Path
import struct,zlib,re
from lzallright import LZOCompressor
z=Path('_work/root/boot/zImage').read_bytes()
p=z.index(b'\x89LZO\0\r\n\x1a\n\x10\x40')+38
img=bytearray()
while 1:
    n,c=struct.unpack_from('>II',z,p)
    if not n: break
    assert c<=n<=262144
    p+=12
    block=z[p:p+c]
    img.extend(LZOCompressor.decompress(block,output_size_hint=n) if c<n else block)
    p+=c
print(re.search(b'Linux version [^\0]+',img).group().decode().strip())
cfg=zlib.decompress(img.split(b'IKCFG_ST\x1f\x8b\x08',1)[1].join([b'\x1f\x8b\x08',b'']),31).decode()
for line in cfg.splitlines():
    if re.search('CONFIG_(BLK_DEV_INITRD|RD_GZIP|DEVTMPFS|EXT4_FS|MMC_BLOCK|MMC_SDHCI_ESDHC_IMX|FEC|SERIAL_IMX|NFS_FS|UBIFS_FS|CMDLINE|IKCONFIG|VIRTIO_MMIO|SQUASHFS|EARLY_PRINTK|CPU_V7|BLK_DEV_RAM)[ =]',line):
        print(line)
