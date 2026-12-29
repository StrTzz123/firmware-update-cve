"""Restore mode bits and symlinks lost by 7z 16.02. Only for this CramFS."""
import struct, stat, pathlib, os, zlib
img=bytearray(pathlib.Path("sample.fw").read_bytes())
size=struct.unpack_from("<I",img,4)[0]
assert img[:4] == bytes.fromhex('453dcd28') and size==24891392
crc=struct.unpack_from("<I",img,32)[0]; img[32:36]=bytes(4)
print('CramFS CRC32:', hex(crc), 'computed:',hex(zlib.crc32(img[:size])))
assert crc==zlib.crc32(img[:size])
def walk(offset, p):
    mode,uid,n,word=struct.unpack_from("<HHII",img,offset)
    n&=0xffffff
    start=(word>>6)*4
    if stat.S_ISDIR(mode):
        assert p.is_dir() and not p.is_symlink()
        pos=start
        while pos<start+n:
            length=(img[pos+8]&63)*4
            name=img[pos+12:pos+12+length].rstrip(b'\x00').decode()
            assert name not in ('.','..','') and '/' not in name
            walk(pos,p/name)
            pos+=12+length
        assert pos==start+n
    elif stat.S_ISLNK(mode):
        assert p.is_file() and not p.is_symlink()
        dest=p.read_text()
        print("link",p,dest)
        assert dest == {"bin/user_agent": "/var/etc/user_agent", "cfg": "data/cfg", "style/qr_gen/qr.json": "qr_en.json"}[str(p.relative_to("_work/rootfs"))]
        p.unlink()
        p.symlink_to(dest)
        return
    else:
        assert stat.S_ISREG(mode) and p.is_file() and not p.is_symlink() and p.stat().st_size==n
    p.chmod(mode&0o777)
walk(64, pathlib.Path('_work/rootfs'))
