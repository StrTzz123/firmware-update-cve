#!/usr/bin/env python3
"""Minimal PE32 header / section / import dumper (stdlib only)."""
import sys, struct
d = open(sys.argv[1], 'rb').read()
pe = struct.unpack('<I', d[0x3c:0x40])[0]
assert d[pe:pe+4] == b'PE\0\0'
mach, nsec, ts, psym, nsym, ohsz, chars = struct.unpack('<HHIIIHH', d[pe+4:pe+24])
opt = pe + 24
magic, lmaj, lmin, szcode, szinit, szuninit, ep, bcode = struct.unpack('<HBBIIIII', d[opt:opt+24])
base, secalign, filealign = struct.unpack('<III', d[opt+28:opt+40])
szimg, szhdr, csum = struct.unpack('<III', d[opt+56:opt+68])
dd = opt + 96
print("machine=0x%x nsec=%d entry=0x%x imagebase=0x%x sizeimage=0x%x sizeofheaders=0x%x" % (mach, nsec, ep, base, szimg, szhdr))
ddoff = [struct.unpack('<II', d[dd+8*i:dd+8*i+8]) for i in range(16)]
secs = []
so = opt + ohsz
for i in range(nsec):
    nm, vsz, va, rsz, ro = struct.unpack('<8sIIII', d[so+40*i:so+40*i+24])
    secs.append((nm.rstrip(b'\0').decode(), va, vsz, ro, rsz))
    print("  sec %-8s VA=0x%08x VSize=0x%08x Raw=0x%08x RawSize=0x%08x" % (secs[-1][0], va, vsz, ro, rsz))
def rva2off(rva):
    for nm, va, vsz, ro, rsz in secs:
        if va <= rva < va + max(vsz, rsz):
            return ro + (rva - va)
    return None
print("data dirs: export=%s import=%s" % (ddoff[0], ddoff[1]))
imp_rva, imp_sz = ddoff[1]
if imp_rva:
    o = rva2off(imp_rva)
    total = 0
    while True:
        oft, tds, fwd, name_rva, ft = struct.unpack('<IIIII', d[o:o+20])
        if not name_rva: break
        no = rva2off(name_rva); dll = d[no:d.index(b'\0', no)].decode()
        names = []
        t = rva2off(oft or ft); k = 0
        while True:
            v = struct.unpack('<I', d[t+4*k:t+4*k+4])[0]
            if not v: break
            if v & 0x80000000:
                names.append("#%d" % (v & 0xffff))
            else:
                ho = rva2off(v); names.append(d[ho+2:d.index(b'\0', ho+2)].decode())
            k += 1
        total += len(names)
        print("  IMPORT %-20s (%d funcs): %s" % (dll, len(names), ", ".join(names[:400])))
        o += 20
    print("  total imported functions:", total)
for a in sys.argv[2:]:
    va = int(a, 16); rva = va - base
    o = rva2off(rva)
    print("VA 0x%x -> file off 0x%x : %r" % (va, o, d[o:o+80] if o is not None else None))
