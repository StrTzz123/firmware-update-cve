#!/usr/bin/env python3
"""Extract the observed flash partitions and CIMG payloads from this specific dump."""
from pathlib import Path
import ctypes as C, struct, lzma, zlib, hashlib, re
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN

w = Path('_work/b07_run')
fw = Path('sample.fw').read_bytes()
assert len(fw)==0x800000
print('sample.fw',len(fw),'bytes, sha256',hashlib.sha256(fw).hexdigest())
print('64 KiB units from sysinfo/mtd (end offsets exclusive)')
offset = 0
for name,blocks in [('bootstrap',1),('uboot-env',1),('uboot',3),('rtt-arc',4),('kernel',33),('data.bin',2),('user.jffs2',52)]:
    end=offset+(blocks<<16)
    print(f'{name:14} {offset:#010x} .. {end:#010x} {end-offset:8d} bytes')
    (w/name).write_bytes(fw[offset:end])
    offset=end
assert offset==0x600000 and fw[offset:]==b'\xff'*(len(fw)-offset)
print('0x600000 .. 0x800000 outside table: all FF')
print('Board marker',fw[0xa0:0xc0].split(b'\0')[0])
for s in re.findall(rb'(?:bootcmd=|U-Boot 2010)[ -~]+',fw):print(s.decode())
print('ELF magic occurrences in raw flash:',fw.count(b'\x7fELF'))

def unlzo(z):
    assert z[:9] == b'\x89LZO\0\r\n\x1a\n'
    assert int.from_bytes(z[17:21],'big')==0x03000001  # this stream uses per-block Adler-32
    pos=34+z[33]
    print('  LZOP member', z[34:pos])
    assert zlib.adler32(z[9:pos])==int.from_bytes(z[pos:pos+4],'big')
    pos+=4
    fn=C.CDLL('liblzo2.so.2').lzo1x_decompress_safe
    fn.argtypes=[C.c_char_p,C.c_size_t,C.c_void_p,C.POINTER(C.c_size_t),C.c_void_p]
    result=bytearray()
    while True:
        size=struct.unpack_from('>I',z,pos)[0]
        pos+=4
        if not size:break
        csize,adler=struct.unpack_from('>II',z,pos)
        pos+=8
        assert 0<csize<=size<=0x40000
        data=z[pos:pos+csize]
        pos+=csize
        if csize<size:
            dst=C.create_string_buffer(size)
            length=C.c_size_t(size)
            rc=fn(data,csize,dst,C.byref(length),None)
            assert rc==0 and length.value==size
            data=dst.raw
        assert zlib.adler32(data)==adler
        result.extend(data)
        print(f'  +{len(result)-size:#08x} {csize} -> {size}, Adler-32 OK')
    assert pos==len(z)
    return bytes(result)

def cimg(off, name):
    assert fw[off:off+4]==b'CIMG'
    typ,usize,csize,field=struct.unpack_from('<4I',fw,off+4)
    data=fw[off+64:off+64+csize]
    print(f'CIMG @{off:#x} header 64, type={typ}, stored={csize:#x}, decoded={usize:#x}, field[0x10]={field:#x} -> {name}')
    if typ==3: data=lzma.decompress(data, format=lzma.FORMAT_ALONE)
    elif typ==4: data=unlzo(data)
    else: assert typ==0
    assert len(data)==usize
    (w/name).write_bytes(data)
    return data
cimg(0x50000,'rtt-arc.bin')
a=cimg(0x90000,'rtthread.bin.0')
b=cimg(0xc3040,'rtthread.bin.1')
image=a+b
(w/'rtthread.bin').write_bytes(image)
base=0xa0000000
end=struct.unpack_from('<I',image,0x4c)[0]
assert base+len(image)==end
print(f'ARM little-endian A32 flat image, {len(image)} bytes @ {base:#x} .. {end:#x}, matches word at +0x4c')
print('sha256',hashlib.sha256(image).hexdigest(), 'ELF magic count:', image.count(b'\x7fELF'))
print('RT-Thread marker', [s for s in re.findall(rb'[ -~]{8,}',image) if b'Copyright by rt-thread team' in s])
print('Reset and entry disassembly, A32 LE (Capstone)')
for start,stop in [(0,0x20),(0x68,0xb0),(0x200e8,0x20144)]:
    for i in Cs(CS_ARCH_ARM,CS_MODE_ARM|CS_MODE_LITTLE_ENDIAN).disasm(image[start:stop],base+start):
        print(f'  {i.address:08x}  {i.bytes.hex()}   {i.mnemonic:8} {i.op_str}')
print('Entry pointer at +0xb0:',hex(struct.unpack_from('<I',image,0xb0)[0]))
