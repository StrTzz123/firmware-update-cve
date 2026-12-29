"""Static re-verification of the B04-20 VxWorks ROM (read-only).
usage: python -I rom_verify.py <vxWorks_romCompress.bin> <out_dir>
Decompresses the zlib stream, checks the load base via string literals, and
disassembles the TCP 1023 / TCP 6320 handlers with literal-pool annotation.
"""
import sys, zlib, struct, re
from pathlib import Path
import capstone

src = Path(sys.argv[1]); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
raw = src.read_bytes()
print('rom file size', len(raw))
# locate the zlib stream
off = 0x3045
assert raw[off:off+2] == b'\x78\x9c', raw[off:off+2].hex()
d = zlib.decompressobj()
img = d.decompress(raw[off:])
print('zlib stream at 0x%x -> %d bytes (0x%x), unused tail %d' % (off, len(img), len(img), len(d.unused_data)))
(out / 'rom_dec.bin').write_bytes(img)
BASE = 0x20181000

def cstr(addr):
    o = addr - BASE
    if o < 0 or o >= len(img):
        return None
    e = img.find(b'\0', o)
    s = img[o:e]
    if len(s) == 0 or len(s) > 200 or any(c < 0x20 or c > 0x7e for c in s):
        return None
    return s.decode()

# --- strings of interest and their addresses
for s in [b'Updata dm642 rom, device : IPQAM3.0, filesize = %d.',
          b'Updata dm642 rom, device : IPQAM3.0_loader, filesize = %d.',
          b'File size error!', b'Start receive data!', b'Receive Error!', b'Receive complete!',
          b'Start updata!', b'Start Erase flash!', b'Updata done!', b'Now Rebooting',
          b'FTP_USER %s FTP_PASSWD %s', b'target', b'Write to Flash error', b'fopen FileName']:
    hits = [m.start() for m in re.finditer(re.escape(s), img)]
    print('%-60s %s' % (s.decode(), ' '.join('0x%x/0x%x' % (BASE+h, h) for h in hits[:12])))

md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
md.detail = True
md.skipdata = True

def dis(start_addr, end_addr, fn):
    lines = []
    code = img[start_addr-BASE:end_addr-BASE]
    for ins in md.disasm(code, start_addr):
        note = ''
        m = re.match(r'^(r\d+|sb|sl|fp|ip), \[pc, #(-?0x[0-9a-f]+|\d+)\]$', ins.op_str)
        if ins.mnemonic.startswith('ldr') and m:
            rd = ins.operands[0].reg
            imm = ins.operands[1].mem.disp
            pc = (ins.address + 8) & ~3
            lit = pc + imm
            val = struct.unpack_from('<I', img, lit-BASE)[0] if 0 <= lit-BASE <= len(img)-4 else None
            note = '; [0x%x]=0x%x' % (lit, val)
            s = cstr(val) if val is not None else None
            if s: note += ' "%s"' % s.replace('\n', '\\n').replace('\r', '\\r')
        lines.append('%08x  %08x  %-8s %-40s %s' % (ins.address, struct.unpack_from('<I', img, ins.address-BASE)[0], ins.mnemonic, ins.op_str, note))
    (out / fn).write_text('\n'.join(lines) + '\n')
    return lines

for name, a, b in [('tcp1023_handler.asm', 0x2018f0f8, 0x2018f5a4), ('tcp6320_handler.asm', 0x2018f5a4, 0x2018f900)]:
    L = dis(a, b, name)
    print('==', name, len(L), 'instructions')
    print('\n'.join(L))
