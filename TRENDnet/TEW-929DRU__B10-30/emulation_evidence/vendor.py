from pathlib import Path
import struct,lzma,gzip,os
b=Path('_work/kernel.img').read_bytes()
assert b[0xc0:0xdb].startswith(b'ARM64 OpenWrt Linux-4.4.60')
n=struct.unpack_from('>I',b,0xe0)[0]
k=lzma.decompress(b[0xe8:0xe8+n])
assert k[56:60]==b'ARMd'
Path('_work/vendor.Image').write_bytes(k)
cfg=gzip.decompress(k.split(b'IKCFG_ST',1)[1].split(b'IKCFG_ED',1)[0])
(Path(os.environ['O'])/'vendor.config').write_bytes(cfg)
