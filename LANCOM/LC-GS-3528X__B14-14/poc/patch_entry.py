"""Build a scratch copy of the vendor switch_app whose ELF entry point is replaced
by a small freestanding MIPS harness (cave.S).  The vendor code, GOT and dynamic
relocations are untouched; the real ld.so.1 / libc / libcrypto from the vendor
rootfs are still used to load and relocate it."""
import sys, struct, subprocess, os
from elftools.elf.elffile import ELFFile

src, cave_s, out = sys.argv[1], sys.argv[2], sys.argv[3]
CAVE = 0x1c000000
work = os.path.dirname(cave_s)
obj = os.path.join(work, 'cave.o')
elf = os.path.join(work, 'cave.elf')
subprocess.check_call(['clang', '--target=mipsel-linux-gnu', '-march=mips32r2', '-mabi=32',
                       '-msoft-float', '-c', cave_s, '-o', obj])
subprocess.check_call(['ld.lld', '-Ttext=0x%x' % CAVE,
                       '--build-id=none', '-e', '_start', obj, '-o', elf])
f = open(elf, 'rb'); e = ELFFile(f)
blob = b''
lo = None; hi = None
for s in sorted(e.iter_sections(), key=lambda s: s["sh_addr"]):
    if s['sh_flags'] & 0x2 and s['sh_type'] != 'SHT_NOBITS' and s['sh_size']:
        a = s['sh_addr']
        lo = a if lo is None else min(lo, a)
        hi = a + s['sh_size'] if hi is None else max(hi, a + s['sh_size'])
        blob += b'\0' * (a - lo - len(blob)) + s.data()
stub = e.get_section_by_name('.symtab').get_symbol_by_name('trace_lvl_stub')[0]['st_value']
f.close()
assert lo == CAVE, hex(lo)
print("cave: vaddr 0x%08x..0x%08x (%d bytes)" % (lo, hi, len(blob)))

d = bytearray(open(src, 'rb').read())
e_entry = struct.unpack_from('<I', d, 0x18)[0]
e_phoff = struct.unpack_from('<I', d, 0x1c)[0]
e_phentsize = struct.unpack_from('<H', d, 0x2a)[0]
e_phnum = struct.unpack_from('<H', d, 0x2c)[0]
print("orig entry 0x%08x, %d phdrs" % (e_entry, e_phnum))
off = (len(d) + 0xfff) & ~0xfff
d += b'\0' * (off - len(d)) + blob
# replace the trailing PT_NULL phdr with a PT_LOAD for the cave
idx = None
for i in range(e_phnum):
    p_type = struct.unpack_from('<I', d, e_phoff + i * e_phentsize)[0]
    if p_type == 0:
        idx = i
assert idx is not None
ph = e_phoff + idx * e_phentsize
struct.pack_into('<IIIIIIII', d, ph, 1, off, CAVE, CAVE, len(blob), len(blob), 5, 0x1000)
struct.pack_into('<I', d, 0x18, CAVE)
# redirect GOT[-0x7fd8] (vtss_trace_global_module_lvl_get) to the stub: the trace
# subsystem is not initialised outside the full application and its level query
# recurses forever; returning "trace disabled" only suppresses log output.
GOT_ENTRY_VA, ORIG = 0x1af8ca8, 0xe0d06c
got_off = None
for i in range(e_phnum):
    p_type, p_off, p_va, p_pa, p_fsz, p_msz, p_fl, p_al = struct.unpack_from('<IIIIIIII', d, e_phoff + i * e_phentsize)
    if p_type == 1 and p_va <= GOT_ENTRY_VA < p_va + p_fsz:
        got_off = p_off + GOT_ENTRY_VA - p_va
assert got_off is not None and struct.unpack_from('<I', d, got_off)[0] == ORIG
struct.pack_into('<I', d, got_off, stub)
print("GOT 0x%08x (vtss_trace_global_module_lvl_get 0x%08x) -> stub 0x%08x" % (GOT_ENTRY_VA, ORIG, stub))
open(out, 'wb').write(d)
os.chmod(out, 0o755)
print("patched ->", out, "size", len(d), "new entry 0x%08x (phdr #%d reused)" % (CAVE, idx))
