#!/usr/bin/env python3
"""Static re-verification helper for B13-08 (NETGEAR FVS336Gv3 4.3.3-6).

Disassembles one function of a MIPS64r2/Octeon N32 big-endian ELF with capstone and
annotates, for each instruction:
  * `lw $rX, off($gp)` GOT loads  -> symbol bound by .rel.dyn (N32: SHT_REL, 8-byte
    entries), else the raw slot value and the rodata string it points to;
  * `lui/addiu` pairs             -> computed address and rodata string;
  * `jal` / `jalr`                -> callee symbol (jalr via the last GOT load into $t9).
usage: disasm_verify.py <elf> <symbol|0xaddr> [max_bytes]
Needs: pyelftools + capstone (conda env iotverify).
"""
import sys, struct
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS64, CS_MODE_BIG_ENDIAN

path, target = sys.argv[1], sys.argv[2]
limit = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x400
f = open(path, 'rb'); elf = ELFFile(f)
def va2off(va):
    for seg in elf.iter_segments():
        if seg['p_type'] == 'PT_LOAD' and seg['p_vaddr'] <= va < seg['p_vaddr'] + seg['p_filesz']:
            return va - seg['p_vaddr'] + seg['p_offset']
def read(va, n):
    o = va2off(va)
    if o is None: return b''
    f.seek(o); return f.read(n)
def cstr(va, maxlen=160):
    b = read(va, maxlen)
    if not b: return None
    return b.split(b'\0')[0]
by_name, by_addr = {}, {}
for sec in elf.iter_sections():
    if sec.name in ('.symtab', '.dynsym'):
        for s in sec.iter_symbols():
            if s.name and s['st_value']:
                by_name.setdefault(s.name, (s['st_value'], s['st_size']))
                by_addr.setdefault(s['st_value'], s.name)
if target in by_name:
    addr, size = by_name[target]; size = min(size or limit, limit)
else:
    addr, size = int(target, 16), limit
gp = struct.unpack('>I', elf.get_section_by_name('.reginfo').data()[20:24])[0]
# MIPS executable/DSO: global GOT slots are not described by .rel.dyn; the dynamic
# linker maps dynsym[j] (j >= DT_MIPS_GOTSHT) to GOT index DT_MIPS_LOCAL_GOTNO + j - gotsym.
# GOT entry 0 lives at $gp + 0x7ff0.  .dynamic is parsed by hand (N32: 8-byte entries).
got = {}
ds = elf.get_section_by_name('.dynsym')
dyn = elf.get_section_by_name('.dynamic')
if dyn is not None:
    vals = {}
    for i in range(0, len(dyn.data()), 8):
        tag, val = struct.unpack_from('>II', dyn.data(), i)
        if tag == 0: break
        vals.setdefault(tag, val)
    local_gotno, gotsym = vals.get(0x7000000a), vals.get(0x70000007)
    if gotsym is None and local_gotno is not None and 0x70000011 in vals:
        # invariant: SYMTABNO - GOTSHT = number of global GOT slots
        gsec = elf.get_section_by_name('.got')
        gotsym = vals[0x70000011] - (gsec['sh_size'] // 4 - local_gotno)
    if local_gotno is not None and gotsym is not None and ds is not None:
        for j in range(gotsym, ds.num_symbols()):
            got[gp - 0x7ff0 + 4 * (local_gotno + j - gotsym)] = ds.get_symbol(j).name
for sec in elf.iter_sections():
    if sec.name in ('.rel.dyn', '.rela.dyn'):
        data = sec.data(); step = 8 if sec.name == '.rel.dyn' else 12
        for i in range(0, len(data), step):
            r_off, r_info = struct.unpack_from('>II', data, i) if step == 8 else (struct.unpack_from('>IQ', data, i)[0], struct.unpack_from('>IQ', data, i)[1])
            if r_info >> 8: got[r_off] = ds.get_symbol(r_info >> 8).name
md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS64 | CS_MODE_BIG_ENDIAN)
regs, t9 = {}, None
print(f"# {path}: {target} @ 0x{addr:x} ({size} bytes), $gp=0x{gp:x}")
for ins in md.disasm(read(addr, size), addr):
    m, op = ins.mnemonic, ins.op_str
    p = [x.strip() for x in op.replace(',', ' ').split()] if op else []
    note = ''
    try:
        if m == 'lui': regs[p[0]] = int(p[1], 16) << 16
        elif m == 'addiu' and p[1] in regs and len(p) == 3:
            v = (regs[p[1]] + int(p[2], 16)) & 0xffffffff; regs[p[0]] = v
            s = cstr(v)
            if s and len(s) > 1 and all(32 <= c < 127 or c in (9, 10) for c in s[:60]):
                note = f'= 0x{v:x} -> {s[:110]!r}'
        elif m == 'addiu' and len(p) == 3: regs.pop(p[0], None)
        elif m == 'move' and p[1] in regs: regs[p[0]] = regs[p[1]]
        elif m == 'lw' and p[-1].endswith('($gp)'):
            off = int(p[1].split('(')[0], 16); slot = gp + (off if off < 0x8000 else off - 0x10000)
            raw = struct.unpack('>I', read(slot, 4))[0]
            s = cstr(raw) if 0x10000000 <= raw < 0x20000000 else None
            note = f'GOT[0x{slot:x}] = ' + (f'<{got[slot]}>' if slot in got else f'0x{raw:x}' + (f' -> {s[:100]!r}' if s else ''))
            if s: regs[p[0]] = raw
            if p[0] == '$t9': t9 = got.get(slot) or (f'sub_{raw:x}' if raw else None)
        elif m == 'jalr':
            note = '-> <' + str(got_t9 := t9) + '>' if p[-1] == '$t9' and t9 else ''
        elif m == 'jal': note = f'-> <{by_addr.get(int(p[0], 16), p[0])}>'
        elif m == 'bal': note = f'-> <{by_addr.get(int(p[0], 16), p[0])}>'
    except Exception as e:
        note = f'(err {e})'
    print(f"0x{ins.address:08x}: {m:10s} {op:36s} {note}")
