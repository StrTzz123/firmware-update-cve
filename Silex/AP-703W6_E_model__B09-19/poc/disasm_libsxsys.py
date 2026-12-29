"""Disassemble an address range of /usr/lib/libsxsys.so.2.0 (AArch64, capstone) and annotate
  * PLT calls      (bl #0x3430  -> memcmp)
  * adrp/add pairs (adrp x0,#0xf000 + add x0,x0,#0xc18 -> "firm data is brocken")
so that the listing can be read without the source.

usage: python3 disasm_libsxsys.py <libsxsys.so.2.0> <start_hex> <end_hex>
"""
import re, struct, sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
data = open(path, 'rb').read()
phoff = struct.unpack_from('<Q', data, 0x20)[0]
phentsize, phnum = struct.unpack_from('<HH', data, 0x36)
segs = []
for i in range(phnum):
    p_type, p_flags, p_offset, p_vaddr, _pa, p_filesz, _msz, _al = struct.unpack_from('<IIQQQQQQ', data, phoff + i * phentsize)
    if p_type == 1:
        segs.append((p_vaddr, p_filesz, p_offset))


def file_off(vaddr):
    for v, sz, off in segs:
        if v <= vaddr < v + sz:
            return off + (vaddr - v)
    return None


def c_string(vaddr):
    off = file_off(vaddr)
    if off is None:
        return None
    e = data.find(b'\0', off, off + 48)
    if e < 0:
        return None
    s = data[off:e]
    if len(s) >= 2 and all(32 <= c < 127 or c == 10 for c in s):
        return s.decode().rstrip('\n')
    return None


# PLT: .rela.plt entries -> names, slot i lives at plt_vaddr + 32 + 16*i
shoff = struct.unpack_from('<Q', data, 0x28)[0]
shentsize, shnum, shstrndx = struct.unpack_from('<HHH', data, 0x3a)
secs = [struct.unpack_from('<IIQQQQIIQQ', data, shoff + i * shentsize) for i in range(shnum)]
st = secs[shstrndx]
names = []
for s in secs:
    e = data.index(b'\0', st[4] + s[0])
    names.append(data[st[4] + s[0]:e].decode())
dynsym, dynstr, plt, rela = (secs[names.index(n)] for n in ('.dynsym', '.dynstr', '.plt', '.rela.plt'))
plt_names = {}
for i in range(rela[5] // 24):
    _off, info, _add = struct.unpack_from('<QQq', data, rela[4] + i * 24)
    sym = struct.unpack_from('<I', data, dynsym[4] + (info >> 32) * 24)[0]
    e = data.index(b'\0', dynstr[4] + sym)
    plt_names[plt[3] + 32 + i * 16] = data[dynstr[4] + sym:e].decode()

md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
adrp_val = {}            # register -> address set by the latest adrp (add #imm updates it)
off = file_off(start)
for ins in md.disasm(data[off:off + (end - start)], start):
    line = f' {ins.address:6x}: {ins.mnemonic:8s} {ins.op_str}'
    note = ''
    mo = re.search(r'#0x([0-9a-f]+)$', ins.op_str)
    target = int(mo.group(1), 16) if mo else None
    if ins.mnemonic == 'bl' and target in plt_names:
        note = plt_names[target]
    elif ins.mnemonic == 'adrp':
        adrp_val[ins.op_str.split(',')[0]] = target
    elif ins.mnemonic == 'add' and ',' in ins.op_str:
        d, s, imm = ins.op_str.split(', ')
        if s in adrp_val and imm.startswith('#0x'):
            adrp_val[d] = adrp_val[s] + int(imm[1:], 16)
            s_ = c_string(adrp_val[d])
            note = f'"{s_}"' if s_ else f'= {adrp_val[d]:#x}'
        else:
            adrp_val.pop(d, None)
    else:
        d = ins.op_str.split(',')[0].strip()
        if ins.mnemonic not in ('str', 'stp', 'stur', 'strb', 'strh', 'sturb', 'sturh', 'cmp', 'ccmp', 'tst',
                                'ret', 'br', 'blr') and not ins.mnemonic.startswith('b') and d in adrp_val:
            adrp_val.pop(d, None)
    if note:
        line += f'    ; {note}'
    print(re.sub(r'  +', '  ', line))
