"""Annotate the observed MCU boot sequence, using offsets within sample.fw."""
import capstone as c
import struct
b=open("sample.fw","rb").read()
base=0x08010000
d=c.Cs(c.CS_ARCH_ARM,c.CS_MODE_THUMB|c.CS_MODE_MCLASS)
d.detail=True
sections=[
    ("RCC startup flag poll",0x0801aa7e,0x0801aa90),
    ("RCC register select",0x0805b678,0x0805b6aa),
    ("ADC ch3 and Powerfail decision",0x08022b08,0x08022b4e),
    ("ADC conversions",0x080192b8,0x08019312),
    ("RTC reads",0x08015996,0x080159e0),
    ("RTC seconds comparison before LAN listeners",0x0801b5ea,0x0801b622),
    ("Listener init loop: 7 slots, stride 65*32",0x0804dc8e,0x0804dcc6),
    ("Listener init loop continued",0x0804de00,0x0804de40),
    ("Slot +8 handle and +10 port",0x0804dc06,0x0804dc6a),
    ("Ethernet RX descriptors",0x0801bfa6,0x0801c024),
]
for label,a,end in sections:
    print("\n"+label)
    for i in d.disasm(b[a-base:end-base],a):
        desc=""
        if i.mnemonic.startswith('ldr') and '[pc' in i.op_str:
            addr=(i.address+4&~3)+i.operands[1].mem.disp
            desc='  [%08x] = %08x'%(addr,struct.unpack_from('<I',b,addr-base)[0])
        if i.mnemonic=='adr':
            addr=(i.address+4&~3)+i.operands[1].imm
            desc='  %08x %r'%(addr,b[addr-base:addr-base+50].split(b'\0')[0])
        print("%08x %-10s %-28s%s"%(i.address,i.mnemonic,i.op_str,desc))
print("\nStatic constants")
for off in [0x12e88,0x94e4]: print("0x%x float %g"%(base+off,struct.unpack_from('<f',b,off)[0]))
for text in [b'http://192.168.0.100:25000',b':10080/amtron.xml',b'LAN: Listeners Started.',b'Powerfail!']:
    print("file offset %#x %r"%(b.find(text),text))

