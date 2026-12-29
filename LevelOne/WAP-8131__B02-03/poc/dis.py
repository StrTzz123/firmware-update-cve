#!/usr/bin/env python3
"""Minimal AArch64 ELF disassembler helper (capstone) for stripped musl binaries.

usage: dis.py <elf> funcs [fn...]         -> list detected function starts (and callers)
       dis.py <elf> plt                   -> PLT stub -> imported symbol
       dis.py <elf> strings [min] [substr]-> rodata/data strings with vaddr
       dis.py <elf> sym <addr> [len]      -> disassemble a function (auto size when known)
       dis.py <elf> range <start> <end>   -> disassemble an address range
       dis.py <elf> callers <addr>        -> who calls function at addr
Annotates PLT calls with imported symbol names and adrp/add string references.
"""
import struct, sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

def cstr(b, off):
    e = b.find(b'\0', off)
    if e < 0: e = len(b)
    return b[off:e]

PROLOGUES = ('stp', 'sub', 'str', 'paciasp', 'stp', 'pacibsp', 'cbz', 'cbnz', 'tbz', 'tbnz', 'bti', 'scvtf', 'fmov', 'ldr', 'mov', 'sxtw')

class ELF:
    def __init__(self, path):
        self.b = open(path, 'rb').read()
        b = self.b
        assert b[:4] == b'\x7fELF'
        self.shoff, = struct.unpack_from('<Q', b, 0x28)
        self.shentsize, self.shnum, self.shstrndx = struct.unpack_from('<HHH', b, 0x3a)
        self.sections = []
        for i in range(self.shnum):
            o = self.shoff + i * self.shentsize
            name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from('<IIQQQQIIQQ', b, o)
            self.sections.append(dict(name_off=name, type=typ, flags=flags, addr=addr, off=off, size=size, link=link, info=info, entsize=entsize))
        shstr = self.sections[self.shstrndx]['off']
        for s in self.sections:
            s['name'] = cstr(b, shstr + s['name_off']).decode()
        self.by_name = {s['name']: s for s in self.sections}
        dynsym = self.by_name.get('.dynsym')
        dynstr = self.by_name.get('.dynstr')
        self.syms = []
        if dynsym and dynstr:
            n = dynsym['size'] // 24
            stroff = dynstr['off']
            for i in range(n):
                st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from('<IBBHQQ', b, dynsym['off'] + i * 24)
                self.syms.append((cstr(b, stroff + st_name).decode('latin1'), st_value, st_size, st_shndx))
        self.relocs = {}
        for rn in ('.rela.plt', '.rela.dyn'):
            r = self.by_name.get(rn)
            if not r: continue
            for i in range(r['size'] // 24):
                r_off, r_info, r_add = struct.unpack_from('<QQq', b, r['off'] + i * 24)
                self.relocs[r_off] = (self.syms[r_info >> 32][0], r_info & 0xffffffff, r_add)
        self.md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        self.md.detail = False
        # PLT mapping
        self.plt = {}
        plt = self.by_name.get('.plt')
        if plt:
            addr = plt['addr']
            code = b[plt['off']:plt['off'] + plt['size']]
            ins = list(self.md.disasm(code, addr))
            first = ins[0].mnemonic if ins else ''
            entry = 32 if first == 'bti' else 16
            cur = addr + 32
            while cur + 16 <= addr + plt['size']:
                ins_e = list(self.md.disasm(code[cur - addr:cur - addr + 16], cur))
                page = None; got = None
                for i in ins_e:
                    if i.mnemonic == 'adrp':
                        page = int(i.op_str.split(', ')[1].lstrip('#'), 16)
                    elif i.mnemonic == 'ldr' and page is not None and '#0x' in i.op_str:
                        imm = i.op_str.split('#')[1].rstrip(']')
                        got = page + int(imm, 16)
                if got is not None and got in self.relocs:
                    self.plt[cur] = self.relocs[got][0]
                cur += entry
        # function starts: eh_frame_hdr when available, else heuristics
        self.funcs = []
        self.func_end = {}
        eh = self.by_name.get('.eh_frame_hdr')
        if eh and eh['size'] > 12:
            try:
                o = eh['off']
                ehor_ptr_enc, fde_count_enc, table_enc = b[o+1], b[o+2], b[o+3]
                p = o + 4
                if ehor_ptr_enc in (0x1b, 0x0b):
                    eh_frame_ptr = p + 4 + struct.unpack_from('<i', b, p)[0]; p += 4
                elif ehor_ptr_enc in (0x1c, 0x0c):
                    eh_frame_ptr, = struct.unpack_from('<Q', b, p); p += 8
                elif ehor_ptr_enc == 0x10:
                    eh_frame_ptr, = struct.unpack_from('<Q', b, p); p += 8
                if fde_count_enc == 0x01:
                    cnt, = struct.unpack_from('<I', b, p); p += 4
                else:
                    cnt = b[p]; p += 1
                for i in range(cnt):
                    if table_enc in (0x3b, 0x1b):
                        loc, fde = struct.unpack_from('<ii', b, p + 8*i)
                        self.funcs.append((eh_frame_ptr if table_enc == 0x1b else p) + loc)
                    elif table_enc in (0x3c, 0x1c):
                        loc, fde = struct.unpack_from('<qq', b, p + 16*i)
                        self.funcs.append((eh_frame_ptr if table_enc == 0x1c else p) + loc)
            except Exception as ex:
                self.funcs = []
        self.callers = {}
        self.callers_ext = {}
        txt = self.by_name.get('.text')
        if txt:
            code = b[txt['off']:txt['off'] + txt['size']]
            for i in self.md.disasm(code, txt['addr']):
                if i.mnemonic in ('bl',):
                    try:
                        t = int(i.op_str.lstrip('#'), 16)
                    except ValueError:
                        continue
                    if txt['addr'] <= t < txt['addr'] + txt['size']:
                        self.callers.setdefault(t, set()).add(i.address)
                    elif t in self.plt:
                        self.callers_ext.setdefault(self.plt[t], set()).add(i.address)
            if not self.funcs:
                fs = set(self.callers)
                prev_end = txt['addr']
                last = None
                for i in self.md.disasm(code, txt['addr']):
                    if i.mnemonic == 'ret' or (i.mnemonic == 'b' and i.op_str.startswith('#')):
                        last = i.address + 4
                    elif last is not None and i.address == last + 0 and i.address not in fs:
                        # candidate start right after ret/b
                        if i.mnemonic in ('stp', 'sub', 'str', 'paciasp', 'cbz', 'cbnz', 'tbz', 'tbnz', 'bti', 'mov', 'scvtf', 'fmov', 'adrp', 'adr', 'ldr', 'cmp', 'sxtw'):
                            fs.add(i.address)
                        last = None
                    elif last is not None and i.mnemonic == 'nop':
                        pass
                    else:
                        last = None
                self.funcs = sorted(fs)
            self.funcs = sorted(set(self.funcs))
            for idx, f in enumerate(self.funcs):
                self.func_end[f] = self.funcs[idx+1] if idx + 1 < len(self.funcs) else txt['addr'] + txt['size']

    def v2o(self, v):
        for s in self.sections:
            if s['type'] != 8 and s['addr'] <= v < s['addr'] + s['size'] and s['flags'] & 2:
                return s['off'] + (v - s['addr'])
        return None

    def sec_of(self, v):
        for s in self.sections:
            if s['addr'] <= v < s['addr'] + s['size']:
                return s['name']
        return None

    def read(self, v, n):
        o = self.v2o(v)
        return self.b[o:o+n] if o is not None else b''

    def disasm(self, start, end):
        o = self.v2o(start)
        if o is None:
            print('; not mapped'); return
        code = self.b[o:o + (end - start)]
        pages = {}
        last = None
        for i in self.md.disasm(code, start):
            note = ''
            if i.mnemonic in ('bl', 'b', 'b.eq', 'b.ne', 'b.gt', 'b.lt', 'b.ge', 'b.le', 'b.hi', 'b.ls', 'b.hs', 'b.lo', 'cbz', 'cbnz', 'tbz', 'tbnz'):
                try:
                    t = int(i.op_str.split(', ')[-1].lstrip('#'), 16)
                except ValueError:
                    t = None
                if t is not None and t in self.plt:
                    note = '  ; <%s>' % self.plt[t]
                elif t is not None and i.mnemonic == 'bl' and t in self.func_end:
                    note = '  ; -> fn_%x' % t
            if i.mnemonic == 'adrp':
                try:
                    pages[i.op_str.split(', ')[0]] = int(i.op_str.split(', ')[1].lstrip('#'), 16)
                except Exception:
                    pass
            elif i.mnemonic == 'add' and ', #' in i.op_str:
                parts = [p.strip() for p in i.op_str.replace('[', '').replace(']', '').split(',')]
                if len(parts) == 3 and parts[1] in pages:
                    try:
                        imm = int(parts[2].lstrip('#'), 0)
                        v = pages[parts[1]] + imm
                        if i.op_str.startswith(parts[0] + ', ' + parts[1]):
                            sn = self.sec_of(v)
                            if sn in ('.rodata', '.data', '.data.rel.ro'):
                                raw = self.read(v, 160)
                                txt = raw.split(b'\0')[0]
                                if txt and all(32 <= c < 127 or c in (9, 10) for c in txt):
                                    note = '  ; 0x%x: "%s"' % (v, txt.decode())
                                else:
                                    note = '  ; 0x%x [%s]' % (v, sn)
                            elif sn in ('.got', '.bss', '.init_array'):
                                note = '  ; 0x%x [%s]%s' % (v, sn, (' = %s' % self.relocs[v][0]) if v in self.relocs else '')
                            elif i.mnemonic == 'add' and pages[parts[1]] == 0:
                                pass
                    except Exception:
                        pass
            elif i.mnemonic in ('ldr', 'ldrb', 'str') and '#0x' in i.op_str and '[' in i.op_str:
                base = i.op_str[i.op_str.index('[')+1:].split(',')[0].strip()
                if base in pages:
                    try:
                        imm = int(i.op_str.split('#')[1].rstrip(']'), 16)
                        v = pages[base] + imm
                        sn = self.sec_of(v)
                        if sn in ('.got', '.bss', '.data', '.rodata'):
                            note = '  ; [0x%x %s]%s' % (v, sn, (' = %s' % self.relocs[v][0]) if v in self.relocs else '')
                    except Exception:
                        pass
            print('%8x:  %-8s %-44s%s' % (i.address, i.mnemonic, i.op_str, note))

def main():
    e = ELF(sys.argv[1])
    cmd = sys.argv[2] if len(sys.argv) > 2 else 'funcs'
    if cmd == 'funcs':
        for f in e.funcs:
            print('%8x  end=%8x size=%5d  callers=%s' % (f, e.func_end[f], e.func_end[f] - f, ','.join('%x' % c for c in sorted(e.callers.get(f, [])))))
    elif cmd == 'plt':
        for a in sorted(e.plt):
            print('%8x %s  callers=%s' % (a, e.plt[a], ','.join('%x' % c for c in sorted(e.callers_ext.get(e.plt[a], [])))))
    elif cmd == 'strings':
        mn = int(sys.argv[3]) if len(sys.argv) > 3 else 4
        sub = sys.argv[4] if len(sys.argv) > 4 else None
        for sn in ('.rodata', '.data', '.data.rel.ro', '.init_array'):
            s = e.by_name.get(sn)
            if not s: continue
            data = e.b[s['off']:s['off'] + s['size']]
            p = 0
            while p < len(data):
                q = data.find(b'\0', p)
                if q < 0: break
                txt = data[p:q]
                if len(txt) >= mn:
                    try:
                        t = txt.decode('utf-8')
                        if all(32 <= ord(c) < 127 or c in '\t\n' for c in t) and (sub is None or sub in t):
                            print('%8x [%s] %s' % (s['addr'] + p, sn, t))
                    except UnicodeDecodeError:
                        pass
                p = q + 1
    elif cmd == 'sym':
        arg = sys.argv[3]
        v = -1
        for n, val, sz, sh in e.syms:
            if n == arg and sh:
                v = val
        if v < 0:
            v = int(arg, 16)
        end = e.func_end.get(v)
        if end is None and v in e.funcs:
            end = e.func_end[v]
        if end is not None:
            print('; function %x - %x (%d bytes)' % (v, end, end - v))
            e.disasm(v, end)
        else:
            n = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0x200
            print('; no function start at %x, dumping %d bytes' % (v, n))
            e.disasm(v, v + n)
    elif cmd == 'exports':
        sub = sys.argv[3] if len(sys.argv) > 3 else None
        for n, val, sz, sh in sorted(e.syms, key=lambda x: x[1]):
            if sh and val and (sub is None or sub in n):
                print('%8x size=%-5d %s' % (val, sz, n))
    elif cmd == 'range':
        e.disasm(int(sys.argv[3], 16), int(sys.argv[4], 16))
    elif cmd == 'callers':
        v = int(sys.argv[3], 16)
        for c in sorted(e.callers.get(v, [])):
            f = None
            for fr in e.funcs:
                if fr <= c: f = fr
            print('caller %8x in fn_%x' % (c, f or 0))

main()
