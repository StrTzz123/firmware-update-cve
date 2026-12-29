#!/usr/bin/env python3
"""Annotated Thumb disassembly of a function inside a stripped ARM ELF (B05-21 helper).

usage: dis.py <elf> <hex_start> <hex_stop> [--arm] [--clean]
Prints llvm-objdump instructions with
  `; <name>`                    for bl/b targets that are exported symbols (PLT calls)
  `; -> 0x.. "string"`          for PC-relative literal loads (ldr rX,[pc,#n] followed by add rX,pc)
  `; literal 0x..`              for other literal loads
Data words that llvm decodes as instructions are still printed; stop ranges before literal pools.
"""
import re
import subprocess
import sys
from elftools.elf.elffile import ELFFile

path, start, stop = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
arm = '--arm' in sys.argv
raw = open(path, 'rb').read()
elf = ELFFile(open(path, 'rb'))
segs = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']


def vread(va, n):
    for s in segs:
        if s['p_vaddr'] <= va < s['p_vaddr'] + s['p_filesz']:
            o = va - s['p_vaddr'] + s['p_offset']
            return raw[o:o + n]
    return b''


def cstr(va):
    b = vread(va, 160).split(b'\0')[0]
    if 0 < len(b) < 160 and all(9 <= c < 127 for c in b):
        return b.decode().replace('\n', '\\n').replace('\t', '\\t')
    return None


syms = {}
for sec in elf.iter_sections():
    if sec.header['sh_type'] in ('SHT_DYNSYM', 'SHT_SYMTAB'):
        for s in sec.iter_symbols():
            if s.name and s['st_value']:
                syms.setdefault(s['st_value'] & ~1, s.name)
triple = 'armv7-linux-gnueabihf' if arm else 'thumbv7-linux-gnueabihf'
out = subprocess.run(['llvm-objdump', '-d', '--no-show-raw-insn', '--triple=' + triple,
                      '--start-address=0x%x' % (start & ~1), '--stop-address=0x%x' % stop, path],
                     capture_output=True, text=True).stdout
pend = {}
for line in out.splitlines():
    m = re.match(r'\s*([0-9a-f]+):\s+(.*)', line)
    if not m:
        if line.endswith('>:') and start <= int(line.split()[0], 16) < stop:
            print('---- ' + line.strip())
        continue
    addr = int(m.group(1), 16)
    ins = m.group(2).split(' @ ')[0].rstrip()
    note = ''
    m3 = re.search(r'^(ldr(?:\.w)?)\s+(r\d+|sb|sl|fp|ip), \[pc, #(-?(?:0x[0-9a-f]+|\d+))\]', ins)
    if m3:
        la = ((addr + 4) + int(m3.group(3), 0)) & ~3
        b = vread(la, 4)
        if len(b) == 4:
            val = int.from_bytes(b, 'little', signed=True)
            pend[m3.group(2)] = val
            note = '; literal [0x%x] = 0x%08x' % (la, val & 0xffffffff)
            if elf.header['e_type'] == 'ET_EXEC' and val > 0:   # non-PIE: absolute string address
                s = cstr(val)
                if s and len(s) > 1:
                    note += ' "%s"' % s
    m4 = re.match(r'^add(?:\.w)?\s+(r\d+|sb|sl|fp|ip), pc$', ins)
    if m4 and m4.group(1) in pend:
        t = (addr + 4) + pend[m4.group(1)]
        s = cstr(t)
        note = '; -> 0x%x' % t + (' "%s"' % s if s else '')
    m2 = re.search(r'\b(blx|bl|b|b\.(?:ne|eq|hi|ls|gt|lt|ge|le|cc|cs|pl|mi))\s+(?:#)?0x([0-9a-f]+)', ins)
    if m2:
        t = int(m2.group(2), 16)
        name = syms.get(t & ~1)
        if name:
            note = '; ' + name
    print('%08x: %-34s %s' % (addr, ins, note))
