import struct, zlib
from pathlib import Path
from xml.etree import ElementTree as ET
b=Path('_work/maki.img').read_bytes()
assert b[:8]==b'CAKJFQSJ'
i=24
names=['upgrade.xml']
for name in names:
    length=struct.unpack_from('<I',b,i+64)[0]
    data=b[i+128:i+128+length]
    print(name, 'record', i, 'data',i+128, 'length',length)
    if i==24:
        Path('out/upgrade.xml').write_bytes(data)
        names.extend(p.get('SelectFile') for p in ET.fromstring(data.decode('gb2312')).findall('Part'))
    elif name=='kernel_upg.bin':
        offset=data.index(b"\x27\x05\x19\x56")
        size=int.from_bytes(data[offset+12:offset+16],'big')
        kernel=data[offset+64:offset+64+size]
        assert zlib.crc32(kernel)==int.from_bytes(data[offset+24:offset+28],'big')
        k=i+128+offset+64
        print("  uImage", k-64,"kernel",k, size, "data CRC32 OK")
        Path('_work/Image').write_bytes(kernel)
        dt=kernel.index(b'\xd0\x0d\xfe\xed',len(kernel)-400000)
        n=int.from_bytes(kernel[dt+4:dt+8],'big')
        print("  DTB",dt+k,n)
        Path('_work/m6.dtb').write_bytes(kernel[dt:dt+n])
        start=kernel.index(b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\x03')
        gz=zlib.decompressobj(31)
        ram=gz.decompress(kernel[start:])
        assert gz.eof and ram.startswith(b'070701')
        print("  gzip newc initramfs",start+k,len(kernel)-start-len(gz.unused_data),"expanded",len(ram))
        Path('_work/ram.cpio').write_bytes(ram)
    elif name=='app_upg.ubifs':
        offset=data.index(b'UBI#')
        n=data.rindex(b'UBI#')+131072-offset
        print("  UBI",i+128+offset,n)
        Path('_work/app.ubi').write_bytes(data[offset:offset+n])
    i+=128+length
assert i==len(b)
