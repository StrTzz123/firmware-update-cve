#!/usr/bin/env python3
"""llvm-objdump wrapper with symbol/string annotation.

usage: od.py <elf> <symname|hexaddr> [n_bytes|+hexlen]
Prints a function disassembly; `bl` targets are resolved against .dynsym, movw/movt pairs and
PC-relative literal loads are annotated with the C string they point to.
"""
import re, struct, subprocess, sys
from elftools.elf.elffile import ELFFile

path, what = sys.argv[1], sys.argv[2]
f = open(path, 'rb')
elf = ELFFile(f)
syms = {}
for secname in ('.dynsym', '.symtab'):
    sec = elf.get_section_by_name(secname)
    if sec:
        for s in sec.iter_symbols():
            if s.entry.st_value and s.name:
                syms.setdefault(s.entry.st_value & ~1, s.name)


def read(va, n):
    for seg in elf.iter_segments():
        if seg['p_type'] == 'PT_LOAD' and seg['p_vaddr'] <= va < seg['p_vaddr'] + seg['p_filesz']:
            f.seek(va - seg['p_vaddr'] + seg['p_offset'])
            return f.read(min(n, seg['p_vaddr'] + seg['p_filesz'] - va))
    return b''


def cstr(val):
    if not (0x10000 <= val < 0x890000):
        return ''
    raw = read(val, 100)
    txt = raw.split(b'\0')[0]
    if 2 <= len(txt) < 100 and all(32 <= c < 127 or c in (9, 10) for c in txt):
        return '  ; "%s"' % txt.decode().replace('\n', '\\n')
    return ''


if what in (v for k, v in syms.items()):
    pass
addr = None
if what in syms.values():
    addr = [k for k, v in syms.items() if v == what][0]
else:
    addr = int(what, 16) & ~1
size = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x200
out = subprocess.run(['llvm-objdump', '-d', '--no-show-raw-insn', '--start-address=0x%x' % addr,
                      '--stop-address=0x%x' % (addr + size), '--triple=thumbv7', path],
                     capture_output=True, text=True).stdout
lows = {}
for line in out.splitlines():
    m = re.match(r'\s*([0-9a-f]+):\s+(\S+)\s*(.*)', line)
    if not m:
        continue
    a, mn, ops = int(m.group(1), 16), m.group(2), m.group(3)
    extra = ''
    m2 = re.match(r'(r\d|sb|sl|fp|ip|lr), #(.+)$', ops)
    if mn == 'movw' and m2:
        try:
            lows[m2.group(1)] = int(m2.group(2), 0)
        except ValueError:
            pass
    elif mn == 'movt' and m2 and m2.group(1) in lows:
        try:
            v = (int(m2.group(2), 0) << 16) | lows[m2.group(1)]
            extra = '  ; %s=0x%x%s' % (m2.group(1), v, cstr(v))
        except ValueError:
            pass
    m3 = re.match(r'#0x([0-9a-f]+)', ops)
    if mn in ('bl', 'bl', 'b', 'b.w', 'b.n', 'blx', 'bne', 'beq', 'cbz', 'cbnz') and m3:
        t = int(m3.group(1), 16)
        if t in syms:
            extra += '  ; <%s>' % syms[t]
        else:
            extra += cstr(t)
    m4 = re.match(r'\w+, \[pc, #(-?0x[0-9a-f]+|-?\d+)\]', ops)
    if m4:
        lit = ((a + 4) & ~3) + int(m4.group(1), 0)
        raw = read(lit, 4)
        if len(raw) == 4:
            val = struct.unpack('<I', raw)[0]
            extra += '  ; [%x]=0x%x%s' % (lit, val, cstr(val))
    print('%08x  %-8s %s%s' % (a, mn, ops, extra))
