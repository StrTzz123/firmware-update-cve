# Linear capstone disassembly of a raw ARM LE image with LDR-literal annotation.
# usage: python3 -I disasm_ldr.py file vaddr_of_file_offset0 start_off end_off outfile
import sys, struct, re
from pathlib import Path
import capstone
d = Path(sys.argv[1]).read_bytes()
base, s, e = int(sys.argv[2], 0), int(sys.argv[3], 0), int(sys.argv[4], 0)
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
md.skipdata = True
def cstr(v):
    off = v - base
    if 0 <= off < len(d):
        b = d[off:off + 60].split(b'\0')[0]
        if len(b) >= 3 and all(0x20 <= c < 0x7f or c == 10 for c in b):
            return ' ; "%s"' % b.decode('latin1').rstrip('\n')
    return ''
out = []
for ins in md.disasm(d[s:e], base + s):
    note = ''
    m = re.search(r'\[pc, #(-?0x[0-9a-f]+|-?\d+)\]', ins.op_str)
    if ins.mnemonic.startswith('ldr') and m:
        a = (ins.address + 8 + int(m.group(1), 0)) & ~3
        off = a - base
        if 0 <= off <= len(d) - 4:
            v = struct.unpack_from('<I', d, off)[0]
            note = ' ; [%#x]=%#x%s' % (a, v, cstr(v))
    out.append('%08x  %-10s %-8s %s%s' % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str, note))
Path(sys.argv[5]).write_text('\n'.join(out) + '\n')
print('instructions', len(out))
