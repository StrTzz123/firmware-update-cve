#!/usr/bin/env python3
"""Make a disposable 2 GiB SD image with one FAT32 partition for this Quark package."""
import math, pathlib, shutil, struct, sys
src, dest = map(pathlib.Path,sys.argv[1:])
sectors, first, res, fatsecs, spc = 4194304, 2048, 32, 4096, 8
size = sectors-first
clusters = (size-res-2*fatsecs)//spc
assert 65525 <= clusters <= fatsecs*128-2
base = first*512
start = (first+res+2*fatsecs)*512
cs = 512*spc
pack = struct.pack_into
fat = bytearray(fatsecs*512)
pack('<II',fat,0,0x0ffffff8,0x0fffffff)
next_free = 2
def alloc(n):
    global next_free
    c = next_free
    next_free += n
    assert next_free <= clusters+2
    for j in range(c,next_free):
        pack('<I',fat,j*4,j+1 if j+1 < next_free else 0x0fffffff)
    return c

def short(name,attr,c,n):
    assert len(name)==11
    d = ((2021-1980)<<9) | (12<<5) | 24
    return struct.pack('<11sBBBHHHHHHHI',name,attr,0,0,0,d,d,c>>16,0,d,c&65535,n)

def entry(name,alias,attr,c,n):
    # VFAT long name preceding a unique 8.3 entry.
    code = 0
    for b in alias:
        code = (((code&1)<<7)+(code>>1)+b)&255
    units = name.encode('utf-16le')
    total = math.ceil(len(units)/26)
    if len(units)%26:
        units = (units+b'\0\0').ljust(total*26,b'\xff')
    data = bytearray()
    for i in range(total,0,-1):
        part = units[(i-1)*26:i*26]
        data.extend(struct.pack('<B10sBBB12sH4s',i|(64 if i==total else 0),
                                part[:10],15,0,code,part[10:22],0,part[22:]))
    return data+short(alias,attr,c,n)

def write_cluster(f,c,items):
    assert len(items) < cs
    f.seek(start+(c-2)*cs)
    f.write(items)

with dest.open('wb') as f:
    f.truncate(sectors*512)
    mbr = bytearray(512)
    pack('<I',mbr,440,0x0b150707)
    pack('<B3sB3sII',mbr,446,0x80,b'\x20\x21\0',0x0c,b'\xfe\xff\xff',first,size)
    mbr[510:]=b'\x55\xaa'
    f.write(mbr)
    boot = bytearray(512)
    boot[:11] = b'\xeb\x58\x90MSWIN4.1'
    pack('<HBHBHHBHHHII',boot,11,512,spc,res,2,0,0,0xf8,0,63,255,first,size)
    pack('<IHHIHH',boot,36,fatsecs,0,0,2,1,6)
    pack('<BBBI11s8s',boot,64,128,0,41,0x0b150707,b'BOOT       ',b'FAT32   ')
    boot[510:]=b'\x55\xaa'
    root, sub, grub = alloc(1), alloc(1), alloc(1)
    names = [('image-lspeed-quark.ext3',b'IMAGE-~1EXT'),
             ('bzImage',b'BZIMAGE    '),
             ('core-image-minimal-initramfs-quark.cpio.gz',b'CORE-I~1GZ '),
             ('modules-quark.tgz',b'MODULE~1TGZ')]
    items = short(b'BOOT       ',8,0,0)
    def payload(name,alias):
        path = src/name
        assert path.is_file() and not path.is_symlink()
        n = path.stat().st_size
        c = alloc(math.ceil(n/cs))
        f.seek(start+(c-2)*cs)
        with path.open('rb') as opened:
            shutil.copyfileobj(opened,f,1024*1024)
        return entry(path.name,alias,32,c,n)
    for name,alias in names:
        items+=payload(name,alias)
    items+=entry('boot',b'BOOT       ',16,sub,0)
    write_cluster(f,root,items)
    def dots(c,parent):
        return short(b'.          ',16,c,0)+short(b'..         ',16,parent,0)
    write_cluster(f,sub,dots(sub,0)+entry('grub',b'GRUB       ',16,grub,0))
    write_cluster(f,grub,dots(grub,sub)+payload('boot/grub/grub.conf',b'GRUB    CON'))
    info=bytearray(512)
    pack('<I',info,0,0x41615252)
    pack('<III',info,484,0x61417272,clusters+2-next_free,next_free)
    pack('<I',info,508,0xaa550000)
    for i in (0,6):
        f.seek(base+512*i)
        f.write(boot+info)
    f.seek(base+res*512)
    f.write(fat)
    f.write(fat)
print('MBR partition 1, type 0x0c, LBA',first,'sectors',size,'cluster bytes',cs,'free clusters',clusters+2-next_free)
