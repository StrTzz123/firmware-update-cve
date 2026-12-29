import sys, struct
p = sys.argv[1]
d = open(p, "rb").read()
e_shoff, = struct.unpack_from("<I", d, 0x20)
e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", d, 0x2e)
secs = []
for i in range(e_shnum):
    o = e_shoff + i * e_shentsize
    name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from("<10I", d, o)
    secs.append(dict(name=name, type=typ, addr=addr, off=off, size=size, link=link, entsize=entsize))
shstr = secs[e_shstrndx]
def sname(s):
    e = d.index(b"\0", shstr["off"] + s["name"]); return d[shstr["off"] + s["name"]:e].decode()
sec = {sname(s): s for s in secs}
dyn = sec[".dynamic"]; dynstr = sec[".dynstr"]; dynsym = sec[".dynsym"]
tags = {}
for i in range(dyn["size"] // 8):
    tag, val = struct.unpack_from("<iI", d, dyn["off"] + i * 8)
    if tag == 0: break
    tags[tag] = val
def nm(x):
    e = d.index(b"\0", dynstr["off"] + x); return d[dynstr["off"] + x:e].decode()
syms = []
for i in range(dynsym["size"] // 16):
    name, value, size, info, other, shndx = struct.unpack_from("<IIIBBH", d, dynsym["off"] + i * 16)
    syms.append((nm(name), value, size, shndx))
local_gotno = tags.get(0x7000000a); symtabno = tags.get(0x70000011); gotsym = tags.get(0x70000013)
got = sec[".got"]
print("DT_MIPS_LOCAL_GOTNO=%d DT_MIPS_SYMTABNO=%d DT_MIPS_GOTSYM=%d .got=0x%x _gp=0x%x" % (local_gotno, symtabno, gotsym, got["addr"], got["addr"] + 0x7ff0))
for a in sys.argv[2:]:
    a = int(a, 16)
    idx = (a - got["addr"]) // 4
    if idx < local_gotno:
        print("0x%x -> local GOT entry %d" % (a, idx)); continue
    si = gotsym + idx - local_gotno
    s = syms[si]
    print("0x%x -> GOT[%d] dynsym[%d] %s value=0x%x size=%d shndx=%d" % (a, idx, si, s[0], s[1], s[2], s[3]))
