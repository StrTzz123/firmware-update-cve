#!/usr/bin/env python3
"""capstone helper for the Thumb-2 ELF /customer/ipcamera (B08-17); used to produce the disassembly screenshots.
needs capstone + pyelftools (iotverify env):  python disasm.py <ipcamera> range 0x1292d8 0x129404
usage: dis.py <elf> cmd ...
  fn   <hexaddr> [maxlen]        disassemble function (stops at pop {..,pc}/bx lr after >=4 insns)
  range <hexstart> <hexend>
  syms <prefix|substring>        list dynsym symbols whose name contains substring
  near <hexaddr> [n]             nearest dynsym symbols
  str  <hexaddr> [n]             print C strings at addr
  xref <hexaddr>                 find literal-pool words == addr and ldr pc-rel refs to them
  xstr <substr>                  find string offsets in file + vaddr
  callee <hexstart> <hexend>     list bl/ blx targets with resolved names
"""
import sys, struct, re
from pathlib import Path
import capstone
from capstone import arm as A
from elftools.elf.elffile import ELFFile

md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
md.detail = True
md.skipdata = True

class Bin:
    def __init__(self, path):
        self.f = open(path, 'rb')
        self.elf = ELFFile(self.f)
        self.segs = []
        for s in self.elf.iter_segments():
            if s['p_type'] == 'PT_LOAD':
                self.segs.append((s['p_vaddr'], s['p_filesz'], s['p_offset'], s['p_memsz']))
        self.raw = Path(path).read_bytes()
        self.syms = {}
        for sec in self.elf.iter_sections():
            if sec.header['sh_type'] in ('SHT_DYNSYM', 'SHT_SYMTAB'):
                for sym in sec.iter_symbols():
                    if sym['st_value'] and sym.name:
                        self.syms[sym['st_value'] & ~1] = sym.name
        self.symname = {v: k for k, v in self.syms.items()}
    def off(self, va):
        for v, fs, off, ms in self.segs:
            if v <= va < v + fs:
                return va - v + off
        return None
    def va(self, off):
        for v, fs, o, ms in self.segs:
            if o <= off < o + fs:
                return off - o + v
        return None
    def u32(self, va):
        o = self.off(va)
        return struct.unpack_from('<I', self.raw, o)[0] if o is not None else None
    def cstr(self, va, maxlen=200):
        o = self.off(va)
        if o is None: return None
        e = self.raw.find(b'\0', o, o + maxlen)
        if e < 0: return None
        b = self.raw[o:e]
        if len(b) == 0: return ''
        try:
            s = b.decode('ascii')
        except UnicodeDecodeError:
            return None
        if all(32 <= ord(c) < 127 or c in '\n\r\t' for c in s):
            return s
        return None
    def name(self, va):
        va &= ~1
        # function symbols: exact, else nearest below within 0x80 (/arm stubs/)
        if va in self.syms: return self.syms[va]
        cands = [a for a in self.syms if a <= va < a + 0x80]
        if cands:
            a = max(cands)
            return f'{self.syms[a]}+0x{va-a:x}'
        return None

def plt_resolve(b, va):
    """ARM PLT stub: add ip,pc,#a ; add ip,ip,#r ; ldr pc,[ip,#o]!  -> GOT slot -> imported symbol name."""
    o = b.off(va)
    if o is None: return None
    w = struct.unpack_from('<3I', b.raw, o)
    if (w[0] & 0xfffff000) != 0xe28fc000 or (w[1] & 0xfffff000) != 0xe28cc000: return None
    if (w[2] & 0x0ff0f000) != 0x05b0f000 or ((w[2] >> 16) & 0xf) != 0xc: return None
    def ror8(x):
        r = 2 * ((x >> 8) & 0xf)
        return ((x & 0xff) >> r) | (((x & 0xff) << (32 - r)) & 0xffffffff)
    imm12 = w[2] & 0xfff
    if ((w[2] >> 23) & 1) == 0: imm12 = -imm12
    got = va + 8 + ror8(w[0]) + ror8(w[1]) + imm12
    rel = b.elf.get_section_by_name('.rel.plt'); dyn = b.elf.get_section(rel['sh_link'])
    for r in rel.iter_relocations():
        if r['r_offset'] == got:
            return dyn.get_symbol(r['r_info_sym']).name
    return None

def resolve_reg(b, insns, idx, reg, verbose=True):
    """backtrack simple 'ldr rX,[pc,#imm]' / 'movw+movt' / 'add rX,pc' to get constant."""
    i = idx
    movw = movt = None
    while i >= 0 and idx - i < 40:
        ins = insns[i]
        if ins.mnemonic in ('ldr', 'ldr.w') and ins.op_str.startswith(f'{reg}, [pc'):
            m = re.search(r'#(0x[0-9a-f]+|\d+)', ins.op_str)
            if m:
                pc = (ins.address + 4) & ~3
                lit = pc + int(m.group(1), 0)
                val = b.u32(lit)
                if val is not None:
                    s = b.cstr(val) if val > 0x10000 else None
                    if s is not None and len(s) >= 1:
                        return f'0x{val:x} "{s}"'
                    n = b.syms.get(val & ~1)
                    return f'0x{val:x}' + (f' <{n}>' if n else '')
        if ins.mnemonic == 'movw' and ins.op_str.startswith(f'{reg}, #'):
            movw = int(ins.op_str.split('#')[1].split(',')[0], 0)
        if ins.mnemonic == 'movt' and ins.op_str.startswith(f'{reg}, #'):
            movt = int(ins.op_str.split('#')[1], 0)
            if movw is not None:
                val = (movt << 16) | movw
                s = b.cstr(val)
                return f'0x{val:x}' + (f' "{s}"' if s else '')
        if ins.mnemonic == 'add' and ins.op_str.startswith(f'{reg}, pc'):
            m = re.search(r'#(0x[0-9a-f]+|\d+)$', ins.op_str)
            if m:
                val = ins.address + 4 + int(m.group(1), 0)
                s = b.cstr(val)
                return f'0x{val:x}' + (f' "{s}"' if s else '')
        i -= 1
    return None

def dis_range(b, start, end, stop_at_ret=True, maxins=4000):
    o = b.off(start)
    code = b.raw[o:o + (end - start)]
    out = []
    insns = list(md.disasm(code, start))
    for idx, ins in enumerate(insns):
        line = f'0x{ins.address:06x}: {ins.bytes.hex():10s} {ins.mnemonic:8s} {ins.op_str}'
        ann = []
        m = re.search(r'\[pc, #(0x[0-9a-f]+|\d+)\]', ins.op_str)
        if m and ins.mnemonic.startswith('ldr'):
            pc = (ins.address + 4) & ~3
            lit = pc + int(m.group(1), 0)
            val = b.u32(lit)
            if val is not None:
                s = b.cstr(val)
                n = b.syms.get(val & ~1)
                if s is not None: ann.append(f'=0x{val:x} "{s}"')
                elif n: ann.append(f'=0x{val:x} <{n}>')
                else: ann.append(f'=0x{val:x}')
        if ins.mnemonic in ('bl', 'blx', 'b', 'b.w', 'bne', 'beq', 'blt', 'bgt', 'ble', 'bge', 'cbz', 'cbnz', 'bhi', 'bls') or ins.mnemonic.startswith('b'):
            m = re.search(r'#(0x[0-9a-f]+)$', ins.op_str)
            if m:
                t = int(m.group(1), 0)
                if t & 1: t -= 1
                n = b.name(t)
                if n and not n.startswith('+'):
                    ann.append(f'-> {n}')
                elif n:
                    base = b.syms.get(t - int(n.split('+')[1], 16))
                    ann.append(f'-> {n}')
                if t >= 0xf0000 and t < 0x11000:
                    p = plt_resolve(b, t)
                    if p: ann[-1] = f'-> {p}'
        if ins.mnemonic in ('bl', 'blx', 'bx') and not re.search(r'#0x', ins.op_str):
            r = ins.op_str.split(',')[0].strip()
            v = resolve_reg(b, insns, idx, r)
            if v: ann.append(f'; {r}={v}')
        if ins.mnemonic in ('bl', 'blx', 'b.w', 'b') and ins.mnemonic in ('bl', 'blx'):
            # annotate args r0-r3
            args = []
            for rn in ('r0', 'r1', 'r2', 'r3'):
                v = resolve_reg(b, insns, idx, rn)
                if v: args.append(f'{rn}={v}')
            if args: ann.append('; ' + ' '.join(args))
        out.append(line + ('   ; ' + ' | '.join(ann) if ann else ''))
    return out

def main():
    b = Bin(sys.argv[1])
    cmd = sys.argv[2]
    if cmd == 'fn':
        start = int(sys.argv[3], 16) & ~1
        maxlen = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0x600
        lines = dis_range(b, start, start + maxlen)
        n = 0
        for l in lines:
            print(l); n += 1
            if re.search(r'\b(pop\.w\s+\{.*pc\}|pop\s+\{.*pc\}|bx\s+lr)', l) and n > 3:
                break
    elif cmd == 'range':
        for l in dis_range(b, int(sys.argv[3], 16) & ~1, int(sys.argv[4], 16)): print(l)
    elif cmd == 'syms':
        for a, n in sorted(b.syms.items()):
            if sys.argv[3].lower() in n.lower(): print(f'0x{a:06x} {n}')
    elif cmd == 'near':
        va = int(sys.argv[3], 16); n = int(sys.argv[4]) if len(sys.argv) > 4 else 12
        c = sorted(b.syms.items(), key=lambda kv: abs(kv[0] - va))[:n]
        for a, nm in sorted(c): print(f'0x{a:06x} {nm}')
    elif cmd == 'str':
        va = int(sys.argv[3], 16); n = int(sys.argv[4]) if len(sys.argv) > 4 else 1
        for _ in range(n):
            s = b.cstr(va, 400)
            print(f'0x{va:06x}: {s!r}')
            if s is None: break
            va += len(s) + 1
    elif cmd == 'xstr':
        pat = sys.argv[3].encode()
        i = 0
        while True:
            i = b.raw.find(pat, i)
            if i < 0: break
            st = b.raw.rfind(b'\0', 0, i) + 1
            e = b.raw.find(b'\0', i)
            va = b.va(st)
            if va: print(f'file 0x{st:x} va 0x{va:x}: {b.raw[st:e][:100]!r}')
            i += 1
    elif cmd == 'xref':
        tgt = int(sys.argv[3], 16)
        pat = struct.pack('<I', tgt)
        i = 0
        while True:
            i = b.raw.find(pat, i)
            if i < 0: break
            if i % 4 == 0:
                va = b.va(i)
                if va: print(f'literal @0x{va:x}')
            i += 1
    elif cmd == 'callee':
        for l in dis_range(b, int(sys.argv[3], 16) & ~1, int(sys.argv[4], 16)):
            if re.search(r'\b(bl|blx|b\.w|bx)\b', l): print(l)
    elif cmd == 'plt':
        print(plt_resolve(b, int(sys.argv[3], 16) & ~1))

main()
