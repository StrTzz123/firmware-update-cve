#!/usr/bin/env python3
"""Cross-reference certificate-related strings in the B12-22 VxWorks image (MIPS32 BE, static).

Usage: python -I xref_cert.py <image.bin> <out.txt> [window]
Model (from the boot code): image is loaded at physical 0x4000 and runs at kseg0 0x80004000, so
VA = 0x80004000 + file_offset.  Strings are reached through a literal-pool word holding their VA,
loaded with `lui rX,hi(lit)` + `lw rY,lo(lit)(rX)` (or an equivalent pair within a few ops).
"""
import sys, struct
import capstone as cs

img = open(sys.argv[1], 'rb').read()
outp = sys.argv[2]
WIN = int(sys.argv[3]) if len(sys.argv) > 3 else 14
BASE = 0x80004000
assert len(img) == 8745712 and b'VxWorks5.5.1' in img
md = cs.Cs(cs.CS_ARCH_MIPS, cs.CS_MODE_MIPS32 | cs.CS_MODE_BIG_ENDIAN)
md.detail = False
lines = []


def log(*a):
    lines.append(' '.join(str(x) for x in a))


def all_off(needle):
    r, i = [], img.find(needle)
    while i >= 0:
        r.append(i)
        i = img.find(needle, i + 1)
    return r


def ptr_refs(va):
    """literal-pool words equal to va"""
    key = struct.pack('>I', va)
    return all_off(key)


def code_refs(lit_va):
    """instructions that load from literal address lit_va"""
    hi = lit_va >> 16
    lo = lit_va & 0xffff
    hits = []
    n = len(img) // 4
    words = struct.unpack('>%dI' % n, img[:n * 4])
    for i, w in enumerate(words):
        if w >> 26 != 0x0f:                 # lui
            continue
        if (w & 0xffff) != ((hi + (1 if lo >= 0x8000 else 0)) & 0xffff):
            continue
        rt = (w >> 16) & 31
        for j in range(1, 9):
            if i + j >= n:
                break
            x = words[i + j]
            if x >> 26 in (0x23, 0x21) and ((x >> 21) & 31) == rt and (x & 0xffff) == lo:   # lw/lh base(rt)
                hits.append((i + j) * 4)
                break
            if x >> 26 == 0x0f:              # a new lui on the same register restarts the pair
                if ((x >> 16) & 31) == rt:
                    break
    return hits


def direct_refs(va):
    """`lui rX,hi(va)` + `addiu/ori rY, rX, lo(va)` (absolute address of the string formed in code)"""
    hi = va >> 16
    lo = va & 0xffff
    hits = []
    n = len(img) // 4
    words = struct.unpack('>%dI' % n, img[:n * 4])
    for i, w in enumerate(words):
        if w >> 26 != 0x0f:                 # lui
            continue
        if (w & 0xffff) != ((hi + (1 if lo >= 0x8000 else 0)) & 0xffff):   # lui carries for sign-extended lo
            continue
        rt = (w >> 16) & 31
        for j in range(1, 7):
            if i + j >= n:
                break
            x = words[i + j]
            if x >> 26 in (0x09, 0x0d, 0x23) and ((x >> 21) & 31) == rt and (x & 0xffff) == lo:
                hits.append((i * 4, (i + j) * 4))
                break
    return hits


def dis(off, n=WIN):
    code = img[off:off + n * 4]
    res = []
    for ins in md.disasm(code, BASE + off):
        res.append((ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str))
    return res


targets = [
    (b'/romfs/etc.tar.gz\x00', 'boot: extract default /etc bundle from the RFS volume'),
    (b'/sflash/etc\x00', 'target directory of the extraction'),
    (b'Unable to open /romfs/etc.tar.gz\x00', 'failure message printed when /romfs is not available'),
    (b'certManager\x00', 'certManager task name'),
    (b'/sflash/etc/ca\x00', 'CA directory on the device data flash'),
    (b'Failed to load CA certificate and/or key! crt=[%s] key=[%s]\x00', 'certGenerate: load issuer CA'),
    (b'certGenerate\x00', 'certGenerate'),
    (b'Failed to generate key pair!\x00', 'certGenerate: key pair'),
    (b'Failed to generate key and/or CSR!\x00', 'certGenerate: CSR'),
    (b'Failed to set crt eof day!\x00', 'certGenerate: validity'),
    (b'Fanvil Technology Co., Ltd\x00', 'subject O='),
    (b'Error creating X509_STORE_CTX object\x00', 'verify step'),
    (b'client.pem\x00', 'output file name'),
    (b'/sflash/etc/defDeviceCert\x00', 'default device certificate'),
    (b'/sflash/etc/deviceCert\x00', 'device certificate'),
]
for needle, why in targets:
    offs = [o for o in all_off(needle)]
    if not offs and needle.endswith(b'\x00'):
        offs = all_off(needle[:-1])
    log('=' * 100)
    log(f'string {needle!r}  -- {why}')
    for o in offs:
        va = BASE + o
        lits = ptr_refs(va)
        log(f'  string file={o:#08x} VA={va:#010x}  literal-pool words at: ' +
            ', '.join(f'file={l:#08x}/VA={BASE + l:#010x}' for l in lits) if lits else
            f'  string file={o:#08x} VA={va:#010x}  NO literal-pool pointer found')
        for l in lits[:4]:
            for c in code_refs(BASE + l):
                log(f'    code ref: literal VA={BASE + l:#010x} loaded at file={c:#08x} VA={BASE + c:#010x}')
        for a0, a1 in direct_refs(va):
            log(f'    code ref (absolute address formed in code): lui at file={a0:#08x} VA={BASE + a0:#010x}, '
                f'addiu/lw at file={a1:#08x} VA={BASE + a1:#010x}')
    if offs:
        o = offs[0]
        # raw bytes of the string as stored
        log(f'  bytes: {img[o:o + len(needle)].hex()}')

# Disassembly windows for the two most relevant sites (filled in by a second pass below)
extra = []
if len(sys.argv) > 4:
    for spec in sys.argv[4].split(','):
        name, off = spec.split('=')
        extra.append((name, int(off, 16)))
for name, off in extra:
    log('=' * 100)
    log(f'disassembly window: {name} @ file={off:#08x} VA={BASE + off:#010x}')
    for addr, b, mn, op in dis(off, WIN):
        log(f'  {addr:08x}  {b}  {mn:8s} {op}')

open(outp, 'w').write('\n'.join(lines) + '\n')
print('\n'.join(lines))
