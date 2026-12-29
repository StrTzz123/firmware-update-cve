"""Build the shot.py specs of image/1.png and image/2.png from the unpacked flash image.

Usage: disasm_shots.py <flash_image.bin> <report_dir>     (then: python tools/shot/shot.py <report_dir>/_work/shots/{1,2}.json)
"""
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mipsutil import Image
im = Image(sys.argv[1])
os.chdir(sys.argv[2])
asm = {int(l[:10], 16): l for lo, hi in ((0x8028921c, 0x802894b8), (0x80288f68, 0x8028921c)) for l in im.disasm(lo, hi)}
SEP = "          ..."


class Snip:
    def __init__(self):
        self.lines, self.addr = [], []

    def add(self, lo, hi):
        if self.lines:
            self.lines.append(SEP); self.addr.append(None)
        for a in range(lo, hi, 4):
            self.lines.append(asm[a]); self.addr.append(a)

    def hl(self, lo, hi):
        idx = [i + 1 for i, a in enumerate(self.addr) if a is not None and lo <= a < hi]
        return [idx[0], idx[-1]]


s = Snip()
s.add(0x8028924c, 0x8028929c)      # size > 0x1FFFFF else -2 ; magic "BDCO" else -3
s.add(0x802892e0, 0x80289348)      # TLV walk: memcpy 8-byte header, key == 0xA -> remember aux ver info
s.add(0x80289378, 0x802893cc)      # copy 0x80 bytes of aux ver info; strstr(aux, "2928E_MIPS34KC") else -6
hl = [s.hl(0x80289258, 0x80289270), s.hl(0x8028927c, 0x8028929c), s.hl(0x80289314, 0x8028931c),
      s.hl(0x8028931c, 0x8028934c), s.hl(0x802893a0, 0x802893c8)]
Path('_work/shots').mkdir(parents=True, exist_ok=True)
Path('_work/shots/1.json').write_text(json.dumps({
    "output": str(Path.cwd() / "image/1.png"), "lang": "text", "start_line": 1, "hl_lines": hl,
    "title": "flash image @0x27921C = runtime 0x8028921C (VxWorks, MIPS32 BE): check(buf, size) applied to every uploaded firmware image - capstone disassembly, flash sha256 a8f268f7...",
    "code": "\n".join(s.lines) + "\n"}, indent=1))
print('1.png lines', len(s.lines), 'hl', hl)

s = Snip()
s.add(0x80289474, 0x802894a0)      # call sha_tail(); 0 -> -8 ; else return 0
s.add(0x80288fcc, 0x80289010)      # sha_tail: size >= 0x41; loop i < 0x40 over the last 64 bytes
s.add(0x802890ec, 0x8028912c)      # SHA256(buf, size - 0x40, md)
s.add(0x80289148, 0x80289160)      # ...called as SHA256(buf, size - 0x40, md)
s.add(0x8028917c, 0x80289204)      # sprintf "%02x" x32 ; strcmp(stored, computed)
hl = [s.hl(0x80289474, 0x802894a0), s.hl(0x80288ff0, 0x80289008), s.hl(0x80289148, 0x80289160),
      s.hl(0x802891a8, 0x802891c4), s.hl(0x802891d4, 0x80289200)]
Path('_work/shots/2.json').write_text(json.dumps({
    "output": str(Path.cwd() / "image/2.png"), "lang": "text", "start_line": 1, "hl_lines": hl,
    "title": "same flash image: sha_tail() 0x80288F68 - the only integrity test = SHA-256 of all preceding bytes against a digest stored inside the uploaded file",
    "code": "\n".join(s.lines) + "\n"}, indent=1))
print('2.png lines', len(s.lines), 'hl', hl)
