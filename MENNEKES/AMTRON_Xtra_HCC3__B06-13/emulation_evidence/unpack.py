"""Extract the application, startup vectors and embedded static HTTP objects only."""
from pathlib import Path
import hashlib, re, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS, CS_MODE_LITTLE_ENDIAN
b=Path("sample.fw").read_bytes()
dest=Path("_work/extracted")
dest.mkdir(exist_ok=True)
(dest/"application.bin").write_bytes(b)
def u(off):
    return struct.unpack_from("<I",b,off)[0]
base=u(12)-4
entry=u(4)
table=b.rindex(b[4:12])-4
assert (base, entry, table, u(0xb2b8))==(0x08010000,0x0801b2a1,0x180c00,0x2002f780)
assert u(16)-base==0x1810e4
print("Not ELF. Inferred ARM Thumb-2, M-profile, little endian. Image base %#010x, reset %#010x."%(base,entry))
print("header+12 points to base+4, header+16 %#010x is the end of loaded data, file end %#010x."%(u(16),base+len(b)))
print("Embedded table file offset %#x, linked %#010x. Word 0 is a placeholder, SP loaded by reset code."%(table,base+table))
for i in (table,table+16,table+32,table+48,0xb2b8,0x180b18,0x180b28):
    print("file %08x: "%i, " ".join("%08x"%u(i+k) for k in range(0,16,4)))
print("Scatter load: RAM [0x20000010,0x20004264) initialized from 0x08190ee0, then zero [0x20004264,0x2002f780).")
for s in [b"STM32F4",b"MENNEKES AMTRON",b"Keil TcpNet",b"lwIP/1.3.1"]:
    print("%08x %s (static string only)"%(b.find(s),s.decode()))
cs=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS|CS_MODE_LITTLE_ENDIAN)
for o,n in [(entry-base-1,12),(0x521e,24),(0x5266,16),(0x20,56)]:
    for ins in cs.disasm(b[o:o+n],base+o):
        print("%08x   %-11s %s"%(ins.address,ins.mnemonic,ins.op_str))
for s in [b'\x7fELF', b'hsqs', b'sqsh',b'070701',b'UBI#',b'Linux version ',b'/sbin/init']:
    print("signature",repr(s),"count",b.count(s))
vec=b[table:table+0x1ac]
(dest/"vectors.bin").write_bytes(vec)
# Provide the absent first-stage vector mapping in a separate boot area.
# Leave every byte of the application unchanged, including the embedded vector table.
Path("_work/reset.bin").write_bytes(struct.pack("<I",u(0xb2b8))+vec[4:])
Path("_work/bank1.bin").write_bytes(b[:0xf0000])
Path("_work/bank2.bin").write_bytes(b[0xf0000:])
print("Static HTTP objects in flash. No network activity implied. Body digest = SHA256.")
for i,match in enumerate(re.finditer(rb"HTTP/1\.1 200 OK\r\nCache-Control:",b),1):
    a=match.start()
    h=b.index(b"\r\n\r\n",a)+4
    n=int(re.search(rb"Content-Length: (\d+)",b[a:h])[1])
    body=b[h:h+n]
    assert len(body)==n
    ext="html" if b"text/html" in b[a:h] else "ico"
    name="obj%02d_%06x"%(i,a)
    (dest/(name+".headers")).write_bytes(b[a:h])
    (dest/(name+"."+ext)).write_bytes(body)
    print("%s: headers=%#x body=%#x length=%d sha256=%s"%(name,a,h,n,hashlib.sha256(body).hexdigest()))

