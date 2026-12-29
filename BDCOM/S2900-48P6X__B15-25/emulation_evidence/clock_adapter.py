"""Experimental Malta clock source for a disposable ELF only. No other BSP changes."""
from pathlib import Path
import hashlib,struct,capstone
work=Path('_work')
original=(work/'boot.elf').read_bytes()
b=bytearray(original)
assert hashlib.sha256(original[4096:]).hexdigest()=='54155c1ac204828701565014bc1e84f24744e44e0ac683152e1d952bc9d35c18'
# Keep original interrupt exclusion, prologue and epilogue. Extend CP0 Count across
# observed wraps, using two words of low guest RAM. Units are approximate (x8).
words=[
    0x40114800, # mfc0 s1,Count
    0x3c088000, # lui t0,0x8000
    0x8d097000, # lw t1,0x7000(t0)
    0x8d107004, # lw s0,0x7004(t0)
    0x0229502b, # sltu t2,s1,t1
    0x020a8021, # addu s0,s0,t2
    0xad117000, # sw s1,0x7000(t0)
    0xad107004, # sw s0,0x7004(t0)
    0x00402021, # move a0,v0
    0x00115742, # srl t2,s1,29
    0x001080c0, # sll s0,s0,3
    0x020a8025, # or s0,s0,t2
    0x001188c0, # sll s1,s1,3
]
words.extend([0]*(17-len(words)))
start=0x80010cd4
off=0x1000+start-0x80010000
rep=struct.pack('>17I',*words)
assert off+len(rep)==0x1000+0xd18
b[off:off+len(rep)]=rep
(work/'clock.elf').write_bytes(b)
md=capstone.Cs(capstone.CS_ARCH_MIPS,capstone.CS_MODE_MIPS32|capstone.CS_MODE_BIG_ENDIAN)
print('clock.elf',hashlib.sha256(b).hexdigest())
for what,data in [('original',original[off:off+len(rep)]),('clock source experiment',rep)]:
    print(what)
    for i in md.disasm(data,start): print(hex(i.address),i.bytes.hex(),i.mnemonic,i.op_str)
