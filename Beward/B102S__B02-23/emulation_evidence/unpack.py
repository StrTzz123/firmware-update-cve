"""Extract this two-part B102S update into an empty staging tree."""
import hashlib, io, pathlib, struct, tarfile, zlib
from pathlib import Path
w = Path('_work')
r = w/'rootfs'
r.mkdir()
def safe(parent, name):
    name = pathlib.PurePosixPath(name)
    if name.is_absolute() or '..' in name.parts:
        raise ValueError(name)
    return parent / name
def put(dest, data, mode):
    dest.parent.mkdir(exist_ok=True, parents=True)
    with dest.open('xb') as f:
        f.write(data)
    dest.chmod(mode & 0o777)
def main():
    parts = sorted((w/'zip').glob('*.udx'))
    assert len(parts) == 2
    print('\n=== UDX header + 256-byte entries: index, file offset, bytes, tag, path, SHA256 ===')
    for j, src in enumerate(parts):
        data = src.read_bytes()
        head = struct.unpack_from('<16I', data)
        print(src.name, head)
        assert head[0] == head[15] == 0x12345678 and head[5] == len(data) and head[6] == j
        cursor = 64 + head[4]*256
        for i in range(head[4]):
            name, size, off, tag = struct.unpack_from('<128sIII', data, 64+256*i)
            name = name.split(b'\0',1)[0].decode('ascii')
            assert name.startswith('/') and off == cursor and off + size <= len(data)
            payload = data[off:off+size]
            print(i, off, size, tag, name, hashlib.sha256(payload).hexdigest())
            mode = 0o755 if (payload.startswith(b'#!') or (payload.startswith(b'\x7fELF') and not name.endswith('.ko'))) else 0o644
            put(safe(r,name[1:]),payload,mode)
            cursor += size
        assert len(data) == cursor + 64 and data[cursor:] == struct.pack("<II52xI",0x12345678,16,0x12345678)
        print("verified 64-byte UDX trailer at offset", cursor)
    for src, directory in [('usr/device_service.tgz','myapp'), ('usr/ix3000.tar','myapp'), ('web/en.tar','web')]:
        print('\n===',src,'->',directory,'(staging for inspection) ===')
        with tarfile.open(r/src,mode='r:gz') as arc:
            for m in arc:
                dest = safe(r/directory, m.name)
                print(oct(m.mode), m.size, m.name)
                if m.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                elif m.isfile():
                    put(dest, arc.extractfile(m).read(), m.mode)
                else:
                    raise ValueError(m.name)
    u = (r/'tmp/uImage_orig12').read_bytes()
    magic,hcrc,ts,size,load,entry,dcrc = struct.unpack_from('>7I',u)
    assert magic == 0x27051956 and size == len(u)-64
    assert zlib.crc32(u[:4]+bytes(4)+u[8:64]) == hcrc and zlib.crc32(u[64:]) == dcrc
    print('uImage: checked header and payload CRC32, load=%#x entry=%#x bytes=%d'%(load,entry,size))
    put(w/'zImage',u[64:],0o644)
    gz = u.index(b'\x1f\x8b\x08',64)
    kernel = zlib.decompress(u[gz:],31)
    put(w/'Image', kernel, 0o644)
    for sig in [b'Linux version ', b'070701', b'hsqs', b'IKCFG_ST']:
        idx = kernel.find(sig)
        print('Uncompressed kernel',sig,'first offset',idx, (kernel[idx:idx+200].split(b'\0')[0] if idx>=0 and sig.startswith(b'Linux') else b''))
if __name__ == '__main__':
    main()
