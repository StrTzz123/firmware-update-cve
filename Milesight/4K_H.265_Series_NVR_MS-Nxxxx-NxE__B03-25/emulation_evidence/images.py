from pathlib import Path
import struct,lzma,zlib
d=Path('_work')
k=(d/'ker').read_bytes()
n=struct.unpack_from('>I',k,12)[0]
p=lzma.decompress(k[64:64+n],format=lzma.FORMAT_ALONE)
assert p[56:60]==b'ARMd'
(d/'Image.vendor').write_bytes(p)
cfg=zlib.decompress(p.split(b'IKCFG_ST')[1],31)
Path('out/vendor.config').write_bytes(cfg)
v=(d/'vmlinuz-virt').read_bytes()
assert v[4:8]==b'zimg' and v[24:28]==b'gzip'
a,b=struct.unpack_from('<II',v,8)
p=zlib.decompress(v[a:a+b],31)
assert p[56:60]==b'ARMd'
(d/'Image.virt').write_bytes(p)
