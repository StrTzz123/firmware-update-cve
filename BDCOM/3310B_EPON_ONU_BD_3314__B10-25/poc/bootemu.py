#!/usr/bin/env python3
"""Function-level Unicorn harness for the BDCOM Boot ROM image of B10-25.

The Boot ROM application (bootstrap.bin, 1,019,264 bytes, MIPS32 big-endian, link base 0x84000000) is
the only component that validates and activates a firmware image. It is executed here with Unicorn 2.1.4
exactly as it is in the firmware file; nothing inside the analysed functions is patched.

Stand-ins for the boot-time environment (all listed by --trace / written into the JSON log):
  * file system: open() / read() / seek()  (0x84042C54 / 0x84040A98 / 0x84040C4C) serve an in-memory copy of
    the image file passed on the command line (the bytes `copy tftp: flash:` would have stored);
  * memory pool: malloc()/free() (0x840A20F4 / 0x840A2104) become a free-list allocator;
  * console: the two printf wrappers (0x84029E0C, 0x840527F4) and putchar (0x8404EA70) render into a buffer;
  * two board hook wrappers that only call a registered BSP routine (0x8402F7A0 -> *0x840F2D48,
    0x840255B0 -> *0x84145818) and 0x840B237C (board init, called after every check) return 0;
  * global pointers that boot code initialises (*(0x8413F580) image-info struct, *(0x840FA820) system info)
    point to zeroed scratch memory; the debug flag read at 0x8400B0FC (*(0x87FFFFF0); the vendor code stops with
    "after decompessing,stop it" if it equals "defl") is left 0, so the run reaches the final `jalr $a0` at 0x8400B168.
Everything else (type dispatch, magic compare, crc32() 0x8402CE30 with its static table at 0x840ECBA0,
the block decoder 0x8400D0D4, strcpy, the comparisons) is vendor code.
"""
import re
import struct
import time

import unicorn
from unicorn import (Uc, UC_ARCH_MIPS, UC_MODE_BIG_ENDIAN, UC_MODE_MIPS32, UC_HOOK_CODE,
                     UC_HOOK_MEM_UNMAPPED)
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3,
                                UC_MIPS_REG_FP, UC_MIPS_REG_GP, UC_MIPS_REG_PC, UC_MIPS_REG_RA, UC_MIPS_REG_S4,
                                UC_MIPS_REG_S5, UC_MIPS_REG_SP, UC_MIPS_REG_V0, UC_MIPS_REG_V1)

BASE = 0x84000000
LOAD, JALR_SITE = 0x8400AB60, 0x8400B168       # load_image(name, info) / jalr $a0 (hand-off)
ERR_BLOCK, ERR_FINAL = 0x8400B130, 0x8400AFB8   # labels reached on "Block checksum" / "Checksum" error
CRC32 = 0x8402CE30
DECODER = 0x8400D0D4               # decode_block(src, src_len, dst) -> decoded length
OPEN, READ, SEEK = 0x84042C54, 0x84040A98, 0x84040C4C
MALLOC, FREE = 0x840A20F4, 0x840A2104
PRINTF, PRINTF2, PUTCHAR = 0x84029E0C, 0x840527F4, 0x8404EA70
BOARD_HOOK, SSP_HOOK, BOARD_INIT, SYSINFO_FN = 0x8402F7A0, 0x840255B0, 0x840B237C, 0x84028BC8
TYPECHECK = 0x8401F4E0
HDR_OFF, GET_TYPE, GET_HW, READLINE = 0x8402B99C, 0x8402ACA0, 0x8402ACD0, 0x840979DC

OUT = 0x80008000                 # decompression target / entry taken from the image header (+0x0C)
INFO, SYSINFO = 0x87080000, 0x87080100
STRBUF, ROMBUF = 0x87090000, 0x87100000
STOP = 0x87D00000                # return address of the analysed function (mapped, never executed)
STACK_TOP = 0x87E00000
MARKER = 0x87FFFFF0              # debug flag: == "defl" -> loader stops instead of jumping to the image
INFO_PTR = 0x8413F580
HEAP_LO, HEAP_HI = 0x86000000, 0x87000000
EMUTIMEOUT = 900                 # seconds per emu_start() call
CHUNK = 0                        # instructions per emu_start(); 0 = single un-chunked call (works for this image)

FMT = re.compile(r"%([-0 #]*)(\d+)?(?:\.(\d+))?([sdxXuc%])")


def P(va):
    """Unicorn applies the MIPS kseg0 -> physical translation: map/read/write via the physical alias."""
    return va & 0x1FFFFFFF


def s32(v):
    return v - 0x100000000 if v & 0x80000000 else v


def fmt_one(m, args, cstr):
    flag, width, prec, conv = m.group(1), m.group(2), m.group(3), m.group(4)
    if conv == "%":
        return "%"
    v = args.pop(0)
    if conv == "s":
        return cstr(v).decode("latin1") if v else ""
    if conv == "c":
        s = chr(v & 0xff)
    elif conv in "di":
        s = str(s32(v))
    elif conv == "u":
        s = str(v)
    elif conv in "xX":
        s = format(v & 0xffffffff, conv)
    if prec:
        s = s.zfill(int(prec))
    if width:
        s = s.ljust(int(width)) if "-" in flag else s.rjust(int(width)) if "0" not in flag else s.zfill(int(width))
    return s


def render(fmt, args, cstr):
    pos = 0
    out = []
    for m in FMT.finditer(fmt):
        out.append(fmt[pos:m.start()])
        out.append(fmt_one(m, args, cstr))
        pos = m.end()
    out.append(fmt[pos:])
    return "".join(out)


class BootRom:
    STUBS = {
        OPEN: "open(name, mode) -> fd 1 (file = image passed on the command line)",
        READ: "read(fd, buf, len) -> bytes copied from the in-memory file",
        SEEK: "seek -> 0", MALLOC: "malloc(size) -> free-list pool", FREE: "free -> 0",
        PRINTF: "printf -> captured", PRINTF2: "printf (0x840527F4) -> captured", PUTCHAR: "putchar -> captured",
        BOARD_HOOK: "BSP hook wrapper -> 0", SSP_HOOK: "ssp hook wrapper -> 0", BOARD_INIT: "board init -> 0",
        SYSINFO_FN: "-> 0",
    }

    def __init__(self, bootstrap: bytes, trace=True):
        uc = self.uc = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_BIG_ENDIAN)
        uc.mem_map(P(0x80000000), 0x02000000)                  # decompressed image
        uc.mem_map(P(BASE), 0x02000000)                        # Boot ROM image + BSS
        uc.mem_map(P(HEAP_LO), HEAP_HI - HEAP_LO)              # stand-in memory pool
        uc.mem_map(P(0x87000000), 0x01000000)                  # info structs, stack, stop address, marker
        uc.mem_write(P(BASE), bootstrap)
        self.trace = trace
        self.console = []
        self.stub_calls = {}
        self.reset()
        self._str_next = STRBUF
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, self._unmapped)
        for a in (OPEN, READ, SEEK, MALLOC, FREE, PRINTF, PRINTF2, PUTCHAR, BOARD_HOOK, SSP_HOOK,
                  BOARD_INIT, SYSINFO_FN, HDR_OFF, GET_TYPE, GET_HW, READLINE):
            uc.hook_add(UC_HOOK_CODE, self._stub, begin=a, end=a)
        uc.hook_add(UC_HOOK_CODE, self._ev_block, begin=ERR_BLOCK, end=ERR_BLOCK)
        uc.hook_add(UC_HOOK_CODE, self._ev_final, begin=ERR_FINAL, end=ERR_FINAL)
        uc.hook_add(UC_HOOK_CODE, self._ev_jalr, begin=JALR_SITE, end=JALR_SITE)

    # ---- environment ------------------------------------------------------------------------------------
    def reset(self):
        self.file, self.pos = b"", 0
        self.heap, self.pool_size = [], {}
        self.heap_next = HEAP_LO
        self.events = []
        self.jalr_target = None
        self.done = False
        self.insn_chunks = 0
        self.local_type = self.local_hw = self.answer = None

    def put32(self, va, v):
        self.uc.mem_write(P(va), struct.pack(">I", v & 0xffffffff))

    def get32(self, va):
        return struct.unpack(">I", self.uc.mem_read(P(va), 4))[0]

    def cstr(self, va, maxn=4096):
        return bytes(self.uc.mem_read(P(va), maxn)).split(b"\0")[0] if va else b""

    def scratch_str(self, b):
        va = self._str_next
        self.uc.mem_write(P(va), b + b"\0")
        self._str_next += len(b) + 16
        return va

    def _unmapped(self, uc, access, address, size, value, data):
        raise RuntimeError(f"unmapped access type={access} addr={address:#010x} size={size} "
                           f"pc={uc.reg_read(UC_MIPS_REG_PC):#010x}")

    def _ret(self, v0=0):
        self.uc.reg_write(UC_MIPS_REG_V0, v0 & 0xffffffff)
        self.uc.reg_write(UC_MIPS_REG_PC, self.uc.reg_read(UC_MIPS_REG_RA))

    def _count(self, a):
        self.stub_calls[a] = self.stub_calls.get(a, 0) + 1

    def _stub(self, uc, address, size, data):
        R = uc.reg_read
        a0, a1, a2 = R(UC_MIPS_REG_A0), R(UC_MIPS_REG_A1), R(UC_MIPS_REG_A2)
        self._count(address)
        if address == OPEN:
            self.fname = self.cstr(a0)
            self._ret(1)
        elif address == READ:
            n = min(a2, len(self.file) - self.pos)
            if n > 0:
                uc.mem_write(P(a1), self.file[self.pos:self.pos + n])
            self.pos += max(n, 0)
            self._ret(n)
        elif address == MALLOC:
            need = (a0 + 31) & ~15
            for i, (p, s) in enumerate(self.heap):
                if s >= need and p:
                    self.heap.pop(i)
                    self.pool_size[p & 0xffffffff] = s
                    self._ret(p)
                    return
            p = self.heap_next
            self.heap_next += need + 32
            if self.heap_next > HEAP_HI:
                raise RuntimeError("stand-in pool exhausted")
            uc.mem_write(P(p), bytes(need))
            self.pool_size[p & 0xffffffff] = need
            self._ret(p)
        elif address == FREE:
            self.heap.append((a0 & 0xffffffff, self.pool_size.get(a0 & 0xffffffff, 0)))   # recycled slot
            self._ret(0)
        elif address in (PRINTF, PRINTF2):
            sp = R(UC_MIPS_REG_SP)
            args = [a1, a2, R(UC_MIPS_REG_A3)]
            fmt = self.cstr(a0).decode("latin1")
            nargs = len([m for m in FMT.finditer(fmt) if m.group(4) != "%"])
            for i in range(max(0, nargs - 3)):
                args.append(struct.unpack(">I", uc.mem_read(P(sp + 16 + 4 * i), 4))[0])
            self.console.append(render(fmt, args, self.cstr))
            self._ret(0)
        elif address == PUTCHAR:
            self.console.append(chr(a0 & 0xff))
            self._ret(a0)
        elif address == HDR_OFF:
            self._ret(0x10)
        elif address == GET_TYPE:
            self._ret(self.local_type)
        elif address == GET_HW:
            self._ret(self.local_hw)
        elif address == READLINE:
            ans = self.answer
            if ans:
                uc.mem_write(P(a0), ans + b"\0")
            self._ret(len(ans) if ans else 0)
        else:
            self._ret(0)

    # ---- observers (read-only) -----------------------------------------------------------
    def _ev_block(self, uc, address, size, data):
        idx = uc.reg_read(UC_MIPS_REG_S5)
        self.events.append({"block_checksum_error": idx})

    def _ev_final(self, uc, address, size, data):
        self.events.append({"file_checksum_error": {"calculated": "%08x" % uc.reg_read(UC_MIPS_REG_A1),
                                                    "file": "%08x" % uc.reg_read(UC_MIPS_REG_V0)}})

    def _ev_jalr(self, uc, address, size, data):
        self.jalr_target = uc.reg_read(UC_MIPS_REG_A0)
        self.events.append({"handoff_jalr": "%08x" % self.jalr_target})
        self.done = True
        uc.emu_stop()

    def run(self, start):
        uc, t0, pc = self.uc, time.time(), start
        for _ in range(4000):
            uc.emu_start(pc, STOP, count=CHUNK, timeout=EMUTIMEOUT * 1000000)
            self.insn_chunks += 1
            pc = uc.reg_read(UC_MIPS_REG_PC)
            if self.done or pc == STOP:
                break
        else:
            raise RuntimeError("emulation did not terminate")
        return time.time() - t0

    def setup_common(self):
        """Boot-time globals the analysed code reads but never initialises itself."""
        self.console = []
        self.stub_calls = {}
        self._str_next = STRBUF
        for va in (0x840F2D48, 0x840F7064, 0x840F7068, 0x840F70FC, 0x840FC7D4, 0x84145818):
            self.put32(va, 0)
        self.put32(INFO_PTR, INFO)
        self.put32(0x840FA820, SYSINFO)
        self.uc.mem_write(P(0x87080000), bytes(0x2000))
        self.uc.mem_write(P(MARKER), bytes(4))
        uc = self.uc
        uc.reg_write(UC_MIPS_REG_SP, STACK_TOP - 0x8000)
        uc.reg_write(UC_MIPS_REG_GP, 0)
        uc.reg_write(UC_MIPS_REG_FP, 0)
        uc.reg_write(UC_MIPS_REG_RA, STOP)
        uc.reg_write(UC_MIPS_REG_V0, 0)

    # ---- the two analysed functions -------------------------------------------------------
    def load_image(self, image: bytes, name=b"flash:image", expect_len=None):
        self.reset()
        self.setup_common()
        self.file = image
        uc = self.uc
        uc.reg_write(UC_MIPS_REG_A0, self.scratch_str(name))
        uc.reg_write(UC_MIPS_REG_A1, INFO + 0x400)
        secs = self.run(LOAD)
        n = expect_len or 0
        mem = bytes(uc.mem_read(P(OUT), n)) if n else b""
        text = "".join(self.console)
        errs = [l.strip() for l in re.findall(r"Error:[^\r\n]*", text)]
        if self.jalr_target is not None:
            verdict = "ACCEPTED - reached hand-off `jalr $a0` (0x8400B168) with $a0 = 0x%08x" % self.jalr_target
        elif errs:
            verdict = "REJECTED - " + errs[-1]
        else:
            verdict = "STOPPED - " + (text[-120:] or "no output")
        return {"file_name_in_guest": name.decode(), "file_bytes": len(image), "seconds": round(secs, 1),
                "emu_start_chunks": self.insn_chunks, "verdict": verdict, "console_errors": errs,
                "events": self.events, "stub_calls": {"0x%08X" % k: v for k, v in sorted(self.stub_calls.items())},
                "console_bytes": len(text),
                "console_head": text[:96], "console_tail": text[-96:].replace("###", ""),
                "image_info": {"load_address_hdr+0x08": "%08x" % self.get32(INFO),
                               "version_hdr+0x18": self.uc.mem_read(P(INFO + 4), 4).decode("latin1"),
                               "field_0x20_hdr+0x20": bytes(self.uc.mem_read(P(INFO + 0xC), 4)).hex(),
                               "image_name_hdr+0x2030": self.cstr(INFO + 0x30, 64).decode("latin1")},
                "memory_at_entry": {"len": len(mem), "sha256": __import__("hashlib").sha256(mem).hexdigest()} if mem else None}

    def typecheck(self, rom: bytes, local_type: int, local_hw: int, answer: bytes):
        self.reset()
        self.setup_common()
        self.local_type, self.local_hw, self.answer = local_type, local_hw, answer
        self.uc.mem_write(P(ROMBUF), rom)
        self.uc.reg_write(UC_MIPS_REG_A0, ROMBUF)
        self.uc.reg_write(UC_MIPS_REG_A1, len(rom))
        secs = self.run(TYPECHECK)
        rc = s32(self.uc.reg_read(UC_MIPS_REG_V0))
        text = "".join(self.console)
        return {"rom_bytes": len(rom), "local_switch_type": "0x%04x" % local_type, "local_hw_version": "0x%02x" % local_hw,
                "new_switch_type": "0x%04x" % struct.unpack_from(">H", rom, 0x10 + 0x3E)[0],
                "new_hw_version": "0x%02x" % rom[0x10 + 0x2F],
                "answer": answer.decode(), "rc": rc, "seconds": round(secs, 2),
                "console": [l for l in re.split(r"[\r\n]+", text) if l.strip()]}
