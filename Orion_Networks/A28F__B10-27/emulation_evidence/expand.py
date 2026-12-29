from pathlib import Path
import zlib,hashlib,struct
w=Path('_work')
d=w/'images'
d.mkdir(exist_ok=True)
for name,pat,offset in [('Bootstrap','Bootstrap_*',0x4311),('NOS','NOS_*',0x21)]:
    src=next((w/'package').glob(pat))
    blob=src.read_bytes()
    print(f'{name}: header={blob[:32].hex(" ")}')
    n=struct.unpack_from('>I',blob,20)[0]
    print(f'header[20:24] BE={n} body bytes={len(blob)-32}')
    assert n == len(blob)-32
    dec=zlib.decompressobj()
    try:
        data=dec.decompress(blob[offset:],64*1024*1024)
        assert dec.eof
    except Exception as ex:
        print('zlib:',repr(ex))
        continue
    print(f'zlib @{offset:#x} eof={dec.eof} consumed={len(blob)-offset-len(dec.unused_data)} trailing={len(dec.unused_data)}; uncompressed={len(data):#x} ({len(data)})')
    print('sha256',hashlib.sha256(data).hexdigest())
    (d/(name+'.bin')).write_bytes(data)
    if name == 'Bootstrap':
        (d/'rom.bin').write_bytes(blob[32:])
    for sig in [b'\x7fELF',b'hsqs',b'sqsh',b'UBI#',b'070701',b'070702',b'-rom1fs-',b'ustar',b'VxWorks',b'Linux version ',b'/sbin/init',b'BusyBox']:
        print(repr(sig), 'count', data.count(sig),'first',hex(data.find(sig)))
