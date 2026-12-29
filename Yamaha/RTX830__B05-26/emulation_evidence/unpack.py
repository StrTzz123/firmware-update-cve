from pathlib import Path
import zlib,hashlib
src=Path('sample.fw').read_bytes()
dest=Path('_work/rootfs')
dest.mkdir(exist_ok=True)
for n,off in enumerate((256,7276704,8515516),1):
    d=zlib.decompressobj(31)
    dat=d.decompress(src[off:],128*1024**2)
    assert d.eof
    end=len(src)-len(d.unused_data)
    print('gzip', n,hex(off),hex(end),'compressed bytes',end-off,'decoded',len(dat),'sha256',hashlib.sha256(dat).hexdigest())
    (dest/f'part{n}.bin').write_bytes(dat)
    if n==2:
        (dest/'gap.bin').write_bytes(src[end:8515516])
        print('between 2 and 3',hex(end),'size',8515516-end)
    if n==3: print('trailer size',len(src)-end)
