import sys,capstone
from pathlib import Path
b=Path('_work/unpacked/image.bin').read_bytes()
c=capstone.Cs(capstone.CS_ARCH_MIPS,capstone.CS_MODE_MIPS32|capstone.CS_MODE_BIG_ENDIAN)
c.skipdata=True
for spec in sys.argv[1:]:
 va,l=[int(x,16) for x in spec.split('+')]
 assert 0x80010000<=va<=va+l<=0x80010000+len(b)
 for i in c.disasm(b[va-0x80010000:][:l],va): print(f'{i.address:08x}  {i.bytes.hex()}  {i.mnemonic:9} {i.op_str}')
