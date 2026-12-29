#!/usr/bin/env python3
"""Minimal MIPS32-BE inspection helper for the B10-27 images (capstone).

usage:
  python3 -I mipsdis.py <image:{nos|boot}> <images_dir> strings <substr> [<substr> ...]
  python3 -I mipsdis.py <image:{nos|boot}> <images_dir> dis <hex_va> <n_instr>
  python3 -I mipsdis.py <image:{nos|boot}> <images_dir> xref <hex_va> [<hex_va> ...]   # lui/addiu pairs + jal targets
  python3 -I mipsdis.py <image:{nos|boot}> <images_dir> bytes <hex_va> <n>

`nos`  = images/NOS.bin       (ELF32 BE, PT_LOAD segments, entry 0x80100000)
`boot` = images/Bootstrap.bin (flat big-endian code, assumed load base 0x83500000)
"""
import struct
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN

BOOT_BASE = 0x83500000


class Image:
    def __init__(self, kind: str, images_dir: Path):
        self.kind = kind
        raw = (images_dir / ('NOS.bin' if kind == 'nos' else 'Bootstrap.bin')).read_bytes()
        self.segs = []          # (vaddr, file_off, filesz)
        if kind == 'nos':
            phoff, phentsize, phnum = struct.unpack_from('>I', raw, 28)[0], struct.unpack_from('>H', raw, 42)[0], \
                struct.unpack_from('>H', raw, 44)[0]
            self.entry = struct.unpack_from('>I', raw, 24)[0]
            for i in range(phnum):
                p_type, p_off, p_va, _, p_filesz = struct.unpack_from('>IIIII', raw, phoff + i * phentsize)
                if p_type == 1:
                    self.segs.append((p_va, p_off, p_filesz))
        else:
            self.entry = BOOT_BASE
            self.segs.append((BOOT_BASE, 0, len(raw)))
        self.raw = raw
        self.lo = min(s[0] for s in self.segs)
        self.hi = max(s[0] + s[2] for s in self.segs)

    def off(self, va: int):
        for v, o, n in self.segs:
            if v <= va < v + n:
                return o + (va - v)
        return None

    def read(self, va: int, n: int):
        o = self.off(va)
        return None if o is None else self.raw[o:o + n]

    def cstr(self, va: int, maxlen=160):
        o = self.off(va)
        if o is None:
            return None
        end = self.raw.find(b'\0', o, o + maxlen)
        if end < 0:
            return None
        b = self.raw[o:end]
        if len(b) == 0 or any(c < 0x20 or c > 0x7E for c in b):
            return None
        return b.decode()

    def find(self, needle: bytes):
        out = []
        start = 0
        while True:
            i = self.raw.find(needle, start)
            if i < 0:
                break
            for v, o, n in self.segs:
                if o <= i < o + n:
                    out.append(v + (i - o))
            start = i + 1
        return out


def disasm(img: Image, va: int, n: int):
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_BIG_ENDIAN)
    code = img.read(va, n * 4)
    if code is None:
        print(f'0x{va:08X}: not mapped')
        return
    last_lui = {}
    for ins in md.disasm(code, va):
        note = ''
        ops = ins.op_str.replace(' ', '').split(',')
        if ins.mnemonic == 'lui' and len(ops) == 2:
            last_lui[ops[0]] = int(ops[1], 0) << 16
        elif ins.mnemonic in ('addiu', 'ori') and len(ops) == 3 and ops[1] == ops[0] and ops[1] in last_lui:
            imm = int(ops[2], 0)
            if ins.mnemonic == 'addiu' and imm >= 0x8000:
                imm -= 0x10000
            addr = last_lui[ops[0]] + imm
            s = img.cstr(addr)
            w = img.read(addr, 4)
            note = f'   ; 0x{addr:08X}' + (f' -> {s!r}' if s else (f' [word 0x{struct.unpack(">I", w)[0]:08X}]' if w else ''))
        elif ins.mnemonic in ('jal', 'j') and ops:
            note = f'   ; -> 0x{int(ops[0], 0):08X}'
            last_lui = {}
        if ins.mnemonic in ('lw', 'sw', 'lbu', 'lb', 'lhu', 'sb') and 'gp' in ins.op_str:
            note = note or ''
        print(f'0x{ins.address:08X}: {ins.bytes.hex()}  {ins.mnemonic:<10} {ins.op_str}{note}')


def xref(img: Image, targets, max_list=40):
    """Find `lui rX,hi` + `addiu/ori rD,rX,lo` pairs (<= 8 instructions apart) and `jal` targets."""
    want = set(targets)
    hits = {}
    CALLER_SAVED = {2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 24, 25}
    for v, o, n in img.segs:
        data = img.raw[o:o + n - 3]
        track = {}                                      # reg -> (hi, instruction address)
        for i in range(0, len(data) - 3, 4):
            w = struct.unpack_from('>I', data, i)[0]
            op = w >> 26
            va = v + i
            rs, rt, rd = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
            if op == 0x0F:                              # lui rt, hi
                track[rt] = ((w << 16) & 0xFFFFFFFF, va)
                continue
            if op in (0x09, 0x0D):                      # addiu / ori rt, rs, imm
                imm = w & 0xFFFF
                if op == 0x09 and imm >= 0x8000:
                    imm -= 0x10000
                if rs in track and va - track[rs][1] <= 32 and rt == rs or (
                        rs in track and va - track[rs][1] <= 32 and rt != rs and rt == 2):
                    pass
                if rs in track and va - track[rs][1] <= 32:
                    addr = (track[rs][0] + imm) & 0xFFFFFFFF
                    if addr in want:
                        hits.setdefault(addr, []).append(va)
                track.pop(rt, None)                     # rt is overwritten
                continue
            if op == 3:                                 # jal
                tgt = ((va + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2)
                if tgt in want:
                    hits.setdefault(tgt, []).append(va)
                for r in CALLER_SAVED:
                    track.pop(r, None)
                continue
            if op == 0:
                if (w >> 0) & 0x3F in (0x21, 0x23, 0x25, 0x20, 0x22, 0x24, 0x2A, 0x2B, 0x0F, 0x10, 0x12, 0x18, 0x19, 0x08) or \
                        ((w >> 0) & 0x3F) in (0x00,) and rd != 0:
                    if rd != 0:
                        track.pop(rd, None)             # jr does not write; jalr writes rd
                continue
            if 0x20 <= op <= 0x26 or 0x28 <= op <= 0x2E or op == 0x0E or op == 0x18 or op == 0x19:
                track.pop(rt, None)                     # loads / trap / blez / bgtz style
    for t in targets:
        lst = hits.get(t, [])
        print(f'0x{t:08X}: {len(lst)} xref(s)' + (' -> ' + ', '.join(f'0x{a:08X}' for a in lst[:max_list]) if lst else ''))


def main():
    kind, images_dir, cmd = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    img = Image(kind, images_dir)
    if cmd == 'strings':
        for needle in sys.argv[4:]:
            hits = img.find(needle.encode())
            print(f'{needle!r}: {len(hits)} hit(s)')
            for h in hits[:12]:
                o = img.off(h)
                s = img.raw[o:img.raw.find(b"\0", o)][:200]
                print(f'   va 0x{h:08X} (file 0x{o:X}): {s!r}')
    elif cmd == 'dis':
        disasm(img, int(sys.argv[4], 16), int(sys.argv[5]))
    elif cmd == 'xref':
        xref(img, [int(a, 16) for a in sys.argv[4:]])
    elif cmd == 'bytes':
        va, n = int(sys.argv[4], 16), int(sys.argv[5])
        b = img.read(va, n)
        for i in range(0, len(b), 16):
            chunk = b[i:i + 16]
            print(f'0x{va + i:08X}: {chunk.hex(" "):<48} {"".join(chr(c) if 32 <= c < 127 else "." for c in chunk)}')
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
