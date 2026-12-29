"""Decode the raw OBJD-T records from this host's QEMU build in 16-bit mode.
Records describe translated blocks, not instruction counts or a full execution history.
"""
from capstone import Cs,CS_ARCH_X86,CS_MODE_16
import re,sys
from pathlib import Path
cs=Cs(CS_ARCH_X86,CS_MODE_16)
for arg in sys.argv[1:]:
    p=Path(arg)
    with (p/'blocks.txt').open('w') as dest:
        for block in (p/'trace.log').read_text().split('----------------'):
            m=re.search(r'^0x([a-f0-9]+):',block,re.M)
            if not m: continue
            data=bytes.fromhex(''.join(re.findall('OBJD-T: ([0-9a-f]+)',block)))
            if not data: continue
            addr=int(m[1],16)
            if len(data)>120 and data.count(0)>len(data)//2:
                print(f'{addr:08x}  ... {len(data)} bytes, mostly zero ...',file=dest)
                continue
            for a,n,mn,op in cs.disasm_lite(data,addr):
                print(f'{a:08x}  {mn:7} {op}',file=dest)
