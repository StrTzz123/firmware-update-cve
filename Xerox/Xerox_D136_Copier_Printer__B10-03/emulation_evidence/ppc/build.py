#!/usr/bin/env python3
"""Generate separate PowerPC ELF loaders. Do not edit the input firmware."""
from pathlib import Path
import struct
W=Path('_work/ppc')
R=W/'rom'
rom=(R/'rom-fff00000.bin').read_bytes()
tbl=list(struct.iter_unpack('>III',rom[0x7fa30:0x7fa30+26*12]))
def pack(*words):return struct.pack('>'+str(len(words))+'I',*words)
def make(name,payload,mapping):
    code=[]
    def li(reg,val):
        code.extend([0x3c000000|(reg<<21)|(val>>16),0x60000000|(reg<<21)|(reg<<16)|(val&65535)])
    if payload!='bootrom':
        image=R/('vx-'+payload+'.raw')
        length=image.stat().st_size
        assert length%4==0
        # QEMU's DTB at 24 MiB intersects the main image. Stage elsewhere, then move into place.
        li(4,0x8000000)
        li(5,0x10000)
        li(6,length//4)
        code.extend([0x7cc903a6,0x80e40000,0x90e50000,0x38840004,0x38a50004,0x4200fff0,0x7c0004ac,0x4c00012c])
    if mapping!='plain':
        # Keep QEMU's 0..2GiB identity map. Transcribe valid upper entries from Wenge's reset table.
        for i,(eff,phys,attr) in enumerate(tbl):
            if i<3 or not eff&0x200:continue
            if i==25:phys=0x70000000
            elif mapping in ('shadow','sdram','board','pci'):phys=(eff&0xfffffc00)-0x80000000
            if mapping=='pci' and i in (4,5,7):phys=(tbl[i][1]&0xfffffc00)|12
            print(f'{name} entry {i:02d}: {eff:08x} {phys:08x} {attr:08x}')
            li(5,i)
            for sel,val in enumerate([eff,phys,attr]):
                li(3,val)
                code.append(0x7c6507a4|(sel<<11))  # tlbwe 3,5,sel
        code.extend([0x7c0004ac,0x4c00012c])
    if mapping in ('sdram','board','pci'):
        # Write only the physical address fields of the two BSP mapping tables in guest RAM.
        # 26 early entries, 37 VM descriptors. Keep permissions, sizes and all instructions.
        a=image.read_bytes()
        pos=0x2c1ac80 if payload=='main' else 0x2d6088
        def rd(p):return struct.unpack_from('>I',a,p-0x10000)[0]
        assert rd(pos-0x1ac)==26 and rd(pos-0x1a8)==37
        for start,count,step,pad in [(pos-0x1a4,26,16,4),(pos,37,32,8)]:
            for off in range(start,start+count*step,step):
                va=rd(off)
                hi,lo=rd(off+pad),rd(off+pad+4)
                assert hi in [2,7,8]
                if hi==8:low=min(lo,0x40000000)
                elif mapping in ('board','pci'):low=va-0x80000000
                else:continue
                assert 0<=low<0x80000000
                high=0
                if mapping=='pci' and va in [0xd0020000,0xd0030000,0xd0c00000,0xd0c0c000]:
                    high=12
                    low=lo
                print(f'{name} PA field {off+pad:08x} for VA {va:08x}: {hi:x}{lo:08x} -> {high:x}{low:08x}')
                li(4,off+pad)
                li(6,high)
                code.append(0x90c40000)
                li(6,low)
                code.append(0x90c40004)
        code.extend([0x7c0004ac,0x4c00012c])
    li(3,2)
    if payload=='bootrom':
        li(4,0xfff00030)
        code.extend([0x7c8903a6,0x4e800420]) # mtctr r4, bctr
    else:code.append(0x48010002) # ba 0x10000
    data=pack(*code)
    base=0x4000000
    hdr=struct.pack('>16sHHIIIIIHHHHHH',b'\x7fELF\x01\x02\x01',2,20,1,base,52,0,0,52,32,1,0,0,0)
    ph=pack(1,0x1000,base,base,len(data),len(data),7,0x1000)
    (W/(name+'.elf')).write_bytes((hdr+ph).ljust(0x1000,b'\0')+data)
for typ in ['main','small','bootrom']:
    for m in ['plain','table','shadow','sdram','board','pci']:
        if typ=='bootrom' and m in ['plain','sdram','board','pci']:continue
        make(typ+'-'+m,typ,m)
