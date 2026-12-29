"""Split this BRN into the two ARM images and the non-executable region."""
import sys, zlib, struct
from pathlib import Path
import capstone as cs
source, dst = map(Path, sys.argv[1:])
data = source.read_bytes()
dst.mkdir()
def word(buf, n):
    return struct.unpack_from('<I',buf,n)[0]
assert data[:3]==b'\x1b*n' and word(data,12)==len(data)-24
print('BRN outer header',data[:24].hex(' '), 'payload',hex(len(data)-24))
for name,o in [('loader',0x18),('main',0xa0018)]:
    assert data[o:o+3]==b'\x1b*m'
    n,base=word(data,o+12),word(data,o+16)
    body=data[o+24:o+24+n]
    assert len(body)==n
    print(f'{name}: header={o:#x} {data[o:o+24].hex(" ")}, payload={o+24:#x}, size={n:#x}, load={base:#010x}')
    if name=='main':
        z=zlib.decompressobj()
        body=z.decompress(body,67108864)
        assert z.eof and z.unused_data==b'\x00'
        print('zlib complete, trailing pad',z.unused_data.hex(),'plain bytes',len(body))
    else:
        assert data[o+24+n:0x20018]==b'\xff'*(0x20018-o-24-n)
        (dst/'resources.bin').write_bytes(data[0x20018:0xa0018])
        assert data[0x23018:0x2301a]==b'BM'
        (dst/'splash.bmp').write_bytes(data[0x23018:0x23018+word(data,0x2301a)])
    (dst/(name+'.bin')).write_bytes(body)
    print('Raw A32 LE (inferred from 8 LDR pc,[pc,#24] vectors, aligned destinations and reset instructions).')
    assert body[:32]==b'\x18\xf0\x9f\xe5'*8
    print('vectors:',*[f'{a:#010x}' for a in struct.unpack_from('<8I',body,32)])
    pc=word(body,32)
    assert 0 <= pc-base < len(body)
    md=cs.Cs(cs.CS_ARCH_ARM,cs.CS_MODE_ARM | cs.CS_MODE_LITTLE_ENDIAN)
    for start,sz in [(0,32),(pc-base,96)]:
        for i in md.disasm(body[start:start+sz],base+start):
            print(f'{i.address:08x} {i.bytes.hex()} {i.mnemonic:9} {i.op_str}')
    for key in (b'\x7fELF',b'Linux version ',b'hsqs',b'070701',b'/sbin/init',b'/bin/busybox',b'Quatro',b'ARM11',b'ThreadX',b'THREADX',b'Inferno MAIN',b'HTTP/1.1'):
        pos=body.find(key)
        print(repr(key), 'hits',body.count(key), repr(body[pos:pos+80].split(b'\x00')[0]) if pos>=0 else '')
