#!/usr/bin/env python3
"""Function-level emulation of the Yamaha SWX2210-8G firmware-update code (Unicorn, MIPS32 BE).

The switch runs a monolithic Nucleus PLUS image (no Linux, no ELF, no file system): qemu-system has
no model for the Realtek board and qemu-user has nothing to execute (see emulation_evidence/). Here the
vendor's own update code is executed directly from the unpacked application image, mapped at its
runtime base (VA = 0x80000000 + file offset):

  0x80290540  firmup_check(cmd, session, int *result, int confirm)
                 xor_decode(buf, len)      0x8056c0b0   in place, 512-byte key at 0x809c9810
                 crc32(buf, len-4, &calc)  0x801012f4   vs. 4-byte trailer at buf+len-4
                 strcmp(buf, "QT08")       0x80102218
                 version words +0x0c/+0x0e/+0x10/+0x12 vs. running image header at 0x80bf0c40
                 -> 2: asks "Update to this firmware? (Y/N)" (image kept for firmup_exec)
  0x80291124  firmup_exec(1)               rom_write(0, buf, len) 0x804d17a4, then reset

The downloaded file is placed where the HTTP client stores it ([0x809e2c4c], end in [0x80e234d8]).
Vendor code runs unmodified for de-obfuscation, CRC32, strcmp, atoi, memcpy, memset, snprintf and
the whole decision logic. Only I/O and OS services are stubbed: printf-like output, syslog, free,
the flash routine (records its arguments instead of writing) and the three reset calls.

Usage: emu_firmup.py <app.bin> <dec.bin> [--running 1,2,14,0] [--revdown 0|1] [--dlstate N] [--json out.json] <image.bin> ...
  --running   version words written into the emulated running-image header (default: vendor 1,2,14,0)
  --revdown   value of the byte the CLI stores for `firmware-update revision-down` ([0x809e2c48])
  --dlstate   value firmup_start() stored in the download-state word ([0x809e2c3c]); the CRC32 step
              only runs while this word is 0 (the CLI command handler passes 0 or 1, see README)
"""
import argparse
import gzip
import hashlib
import json
import re
import struct
import time
from pathlib import Path

from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_BIG_ENDIAN, UC_MODE_MIPS32, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3,
                                UC_MIPS_REG_PC, UC_MIPS_REG_RA, UC_MIPS_REG_SP, UC_MIPS_REG_S2,
                                UC_MIPS_REG_V0)

BASE = 0x80000000                 # application image runtime base
BUF = 0x82000000                  # download buffer (device: malloc(0x480000))
SCRATCH = 0x82400000              # cmd string / session / result words
STACK_TOP = 0x83FF0000
STOP = 0x81FF0000                 # mapped, never executed: return address of the emulated functions
RUNNING_HDR = 0x80BF0C40          # copy of the running firmware's QT08 header (returned by 0x804d1670)
G_BUF, G_END, G_DLSTATE, G_STATE, G_REVDOWN, G_CTX = 0x809E2C4C, 0x80E234D8, 0x809E2C3C, 0x809E2C44, 0x809E2C48, 0x809E2C74

CHECK, EXEC = 0x80290540, 0x80291124
XOR_DEC, CRC32, MEMCPY, STRCMP, SNPRINTF, ATOI = 0x8056C0B0, 0x801012F4, 0x801020FC, 0x80102218, 0x801031AC, 0x801018D0
PRINTF, SESS_PRINT, SYSLOG, FREE, ROM_WRITE, RESET1, RESET2, RESET3 = (
    0x80001DF4, 0x80018A90, 0x803EA40C, 0x8042D588, 0x804D17A4, 0x80016FE0, 0x804D2408, 0x8001705C)

TRACED = {XOR_DEC: "xor_decode", CRC32: "crc32", MEMCPY: "memcpy", STRCMP: "strcmp",
          SNPRINTF: "snprintf", ATOI: "atoi"}
STUBS = {PRINTF: "printf", SESS_PRINT: "session_print", SYSLOG: "syslog", FREE: "free",
         ROM_WRITE: "rom_write", RESET1: "reset_a", RESET2: "reset_b", RESET3: "reset_c"}
# single-instruction probes inside firmup_check / firmup_exec (event, hook address)
PROBES = [(0x802906F8, "crc_stage"), (0x80290720, "crc_compare"), (0x80290760, "crc_mismatch"),
          (0x802907D8, "magic_stage"), (0x802907E4, "magic_compare"), (0x802907F4, "magic_mismatch"),
          (0x80290988, "version_stage"), (0x80290C64, "prohibited_revision"), (0x80290E40, "decision"),
          (0x80290ED0, "ask_yes_no"), (0x80290F04, "not_newer"), (0x80291090, "invalid_revision"),
          (0x8029127C, "rom_write_error"), (0x802911F4, "call_rom_write")]


def P(va):                                     # Unicorn applies the MIPS kseg0 -> physical translation
    return va & 0x1FFFFFFF


def s32(v):
    return v - 0x100000000 if v & 0x80000000 else v


def mini_printf(fmt: bytes, args, cstr=lambda va: "<str>"):
    out, i, n = [], 0, 0

    def take():
        nonlocal n
        v = args[n] if n < len(args) else 0
        n += 1
        return v
    while i < len(fmt):
        c = fmt[i]
        if c != 0x25:
            out.append(chr(c))
            i += 1
            continue
        m = re.match(rb"%(-?0?\d*)(ll|l|h)?([sduxXc%])", fmt[i:])
        spec = m.group(3).decode() if m else "s"
        text = fmt[i:i + m.end()].decode() if m else "%s"
        if spec == "%":
            out.append("%")
        elif spec == "s":
            v = take()
            out.append("<null>" if v == 0 else cstr(v))
        elif spec == "c":
            out.append(chr(take() & 0xFF))
        elif spec == "d":
            out.append(text.replace("ll", "").replace("l", "") % s32(take()))
        else:
            out.append(text.replace("ll", "").replace("l", "") % take())
        i += m.end() if m else 1
    return "".join(out)


class Emu:
    def __init__(self, app: bytes, running_hdr: bytes):
        uc = self.uc = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_BIG_ENDIAN)
        uc.mem_map(P(BASE), 0x02000000)                       # image + bss + globals (32 MiB)
        uc.mem_write(P(BASE), app)
        for va, size in ((BUF, 0x400000), (SCRATCH, 0x10000), (STACK_TOP - 0x20000, 0x20000)):
            uc.mem_map(P(va), size)
        uc.mem_write(P(RUNNING_HDR), running_hdr)
        self.trace, self.events, self.console, self.stopped = {}, [], [], False
        self.crc = self.magic = self.rom = None
        for addr in list(TRACED) + list(STUBS):
            uc.hook_add(UC_HOOK_CODE, self._at, begin=addr, end=addr, user_data=addr)
        for addr, name in PROBES:
            uc.hook_add(UC_HOOK_CODE, self._probe, begin=addr, end=addr, user_data=name)
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, self._unmapped)

    def _cstr(self, va, maxlen=200):
        if va == 0:
            return "<null>"
        return bytes(self.uc.mem_read(P(va), maxlen)).split(b"\0")[0].decode("latin1")

    def _unmapped(self, uc, access, address, size, value, data):
        raise RuntimeError(f"unmapped access type={access} addr={address:#010x} size={size} pc={uc.reg_read(UC_MIPS_REG_PC):#010x}")

    def _ret(self, value=0):
        self.uc.reg_write(UC_MIPS_REG_V0, value & 0xFFFFFFFF)
        self.uc.reg_write(UC_MIPS_REG_PC, self.uc.reg_read(UC_MIPS_REG_RA))

    def _args(self, n):
        """MIPS o32 varargs after $a0: a1-a3 then the caller's stack."""
        uc = self.uc
        sp = uc.reg_read(UC_MIPS_REG_SP)
        regs = [uc.reg_read(r) for r in (UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3)]
        regs += [struct.unpack(">I", bytes(uc.mem_read(P(sp + o), 4)))[0] for o in range(0x10, 0x10 + 4 * n, 4)]
        return regs

    def _at(self, uc, address, size, data):
        addr = data
        if addr in TRACED:
            self.trace[TRACED[addr]] = self.trace.get(TRACED[addr], 0) + 1
            return
        name, a0 = STUBS[addr], uc.reg_read(UC_MIPS_REG_A0)
        if name == "printf":
            text = mini_printf(bytes(uc.mem_read(P(a0), 256)).split(b"\0")[0], self._args(8), self._cstr)
            self.events.append(f"console: {text.rstrip()}")
            self._ret(len(text))
        elif name == "session_print":
            self.events.append(f"console: {self._cstr(uc.reg_read(UC_MIPS_REG_A1)).rstrip()}")
            self._ret(0)
        elif name == "syslog":
            self.events.append(f"syslog(level={uc.reg_read(UC_MIPS_REG_A0)},{uc.reg_read(UC_MIPS_REG_A1)}): "
                               f"{self._cstr(uc.reg_read(UC_MIPS_REG_A2)).rstrip()}")
            self._ret(0)
        elif name == "free":
            self._ret(0)
        elif name == "rom_write":
            a1, a2 = uc.reg_read(UC_MIPS_REG_A1), uc.reg_read(UC_MIPS_REG_A2)
            blob = bytes(uc.mem_read(P(a1), a2)) if a2 else b""
            self.rom = {"a0": uc.reg_read(UC_MIPS_REG_A0), "buf": a1, "len": a2,
                        "sha256": hashlib.sha256(blob).hexdigest(),
                        "magic": blob[:4].decode("latin1"),
                        "version": ".".join("%02u" % v for v in struct.unpack_from(">4H", blob, 0x0C)) if len(blob) > 0x14 else "-"}
            gz = blob.find(b"\x1f\x8b\x08", 0x7A28, 0x7A40)
            if gz > 0:
                app = gzip.decompress(blob[gz:len(blob) - 4])
                self.rom["payload_sha256"] = hashlib.sha256(app).hexdigest()
                self.rom["payload_marker"] = b"TAMPERED-B05-27" in app
            self._ret(0)                                   # success (non-zero would print "ROM write error")
        else:                                              # reset calls: the device reboots here
            self.events.append(f"{name}({uc.reg_read(UC_MIPS_REG_A0)}) -> device reset [emulation stopped]")
            self.stopped = True
            uc.emu_stop()

    def _probe(self, uc, address, size, name):
        sp = uc.reg_read(UC_MIPS_REG_SP)
        if name == "crc_compare":
            calc = bytes(uc.mem_read(P(sp + 0x238), 4))
            stored = bytes(uc.mem_read(P(sp + 0x230), 4))
            self.crc = (struct.unpack("<I", calc)[0], struct.unpack("<I", stored)[0])
            self.events.append(f"crc32 computed {self.crc[0]:#010x} vs trailer {self.crc[1]:#010x} -> "
                               f"{'match' if self.crc[0] == self.crc[1] else 'MISMATCH'}")
        elif name == "magic_compare":                      # at `jal strcmp`: $a1 is loaded in the delay
            magic = self._cstr(uc.reg_read(UC_MIPS_REG_A0))   # slot from $s2 (= image buffer, decoded)
            buf = self._cstr(uc.reg_read(UC_MIPS_REG_S2), 8)
            self.magic = (magic, buf)
            self.events.append(f'strcmp("{magic}", "{buf}")')
        else:
            self.events.append(name)

    def _exec(self, begin, until):
        pc = begin                                           # chunked: plain stop/resume of the same CPU state
        for _ in range(4000):
            self.uc.emu_start(pc, until, count=2_000_000)
            pc = self.uc.reg_read(UC_MIPS_REG_PC)
            if pc == until or self.stopped:
                return
        raise RuntimeError("emulation did not terminate")

    def _call(self, func, a0=0, a1=0, a2=0, a3=0):
        uc = self.uc
        uc.reg_write(UC_MIPS_REG_SP, STACK_TOP - 0x400)
        uc.reg_write(UC_MIPS_REG_RA, STOP)
        for r, v in ((UC_MIPS_REG_A0, a0), (UC_MIPS_REG_A1, a1), (UC_MIPS_REG_A2, a2), (UC_MIPS_REG_A3, a3)):
            uc.reg_write(r, v)
        self._exec(func, STOP)
        return s32(uc.reg_read(UC_MIPS_REG_V0))

    def run(self, blob: bytes, revdown: int, dlstate: int = 0):
        uc, self.events, self.rom, self.stopped = self.uc, [], None, False
        self.trace = {}
        for va, val in ((G_BUF, BUF), (G_END, BUF + len(blob)), (G_DLSTATE, dlstate), (G_STATE, 0), (G_CTX, 0)):
            uc.mem_write(P(va), struct.pack(">I", val))
        uc.mem_write(P(G_REVDOWN), bytes([revdown]))
        uc.mem_write(P(BUF), blob)                           # the file as downloaded (still XOR-obfuscated)
        uc.mem_write(P(SCRATCH), b"firmware-update execute\0" + bytes(0x100))
        result = BUF + 0x3FF000                              # int *result -> writable scratch
        uc.mem_write(P(result), bytes(4))
        t0 = time.time()
        self.events.append("firmup_check(...)")
        rc = self._call(CHECK, SCRATCH, SCRATCH + 0x100, result, 1)
        res = struct.unpack(">I", bytes(uc.mem_read(P(result), 4)))[0]
        state = struct.unpack(">I", bytes(uc.mem_read(P(G_STATE), 4)))[0]
        out = {"check_rc": rc, "result": res, "state": state, "trace": dict(self.trace),
               "crc": ("%#010x" % self.crc[0], "%#010x" % self.crc[1]) if self.crc else None,
               "magic": self.magic, "seconds": round(time.time() - t0, 1)}
        self.events.append(("operator answers Y -> " if rc == 2 else "CLI continues -> ") + "firmup_exec(1)")
        out["exec_rc"] = self._call(EXEC, 1)                # what the CLI handler does after the check / 'Y'
        out["rom_write"] = self.rom
        out["verdict"] = ("WRITTEN TO FLASH: rom_write(0, buf, len=%d)" % self.rom["len"]) if self.rom else "NOT WRITTEN"
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("app")
    ap.add_argument("dec")
    ap.add_argument("images", nargs="+")
    ap.add_argument("--running", default="1,2,14,0")
    ap.add_argument("--revdown", type=int, default=0)
    ap.add_argument("--dlstate", type=int, default=0, help="initial value of the download-state word [0x809e2c3c]")
    ap.add_argument("--json")
    a = ap.parse_args()
    app = Path(a.app).read_bytes()
    hdr = bytearray(Path(a.dec).read_bytes()[:0x100])       # header of the running firmware
    struct.pack_into(">4H", hdr, 0x0C, *(int(x) for x in a.running.split(",")))
    emu = Emu(app, bytes(hdr))
    print(f"unicorn MIPS32 BE, app.bin {len(app)} bytes mapped at {BASE:#x}")
    print(f"firmup_check={CHECK:#x} firmup_exec={EXEC:#x} xor_decode={XOR_DEC:#x} crc32={CRC32:#x} rom_write={ROM_WRITE:#x}")
    print(f"running image header {RUNNING_HDR:#x}: Rev.{'.'.join('%02u' % v for v in struct.unpack_from('>4H', hdr, 0x0C))}, "
          f"revision-down byte={a.revdown}, download-state word={a.dlstate}")
    rows = []
    for f in a.images:
        blob = Path(f).read_bytes()
        r = emu.run(blob, a.revdown, a.dlstate)
        r.update(file=Path(f).name, size=len(blob), file_sha256=hashlib.sha256(blob).hexdigest())
        rows.append(r)
        print(f"\n[{r['file']}] size={r['size']} sha256={r['file_sha256']} [{r['seconds']}s] trace={r['trace']}")
        for e in emu.events:
            print("    " + e)
        print(f"    firmup_check: rc={r['check_rc']} *result={r['result']} state={r['state']} crc(calc, trailer)={r['crc']} magic={r['magic']}")
        if r["rom_write"]:
            print(f"    rom_write: a0={r['rom_write']['a0']} buf={r['rom_write']['buf']:#x} len={r['rom_write']['len']} "
                  f"magic={r['rom_write']['magic']} version={r['rom_write']['version']}")
            print(f"               buffer sha256={r['rom_write']['sha256']}")
            if "payload_sha256" in r["rom_write"]:
                print(f"               inflated application sha256={r['rom_write']['payload_sha256']} "
                      f"contains 'TAMPERED-B05-27': {r['rom_write']['payload_marker']}")
        print(f"    VERDICT: {r['verdict']}")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
