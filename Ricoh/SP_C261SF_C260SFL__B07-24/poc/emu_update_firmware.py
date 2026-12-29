#!/usr/bin/env python3
"""B07-24 (Ricoh SP C261SF/C260SFL, firmware V1.25) - function-level emulation of
the vendor firmware-update path with Unicorn.

The ARM code itself is NOT modified: the application image decompressed from
1.25.brn (main.bin, linked at VA 0) is mapped at address 0 and the vendor's own
functions are executed:

    firmware_Update (0x34C18C)  -> RDFirmwareData (0x34C038)
        -> ReadFirmwareData (0x34BD44)   24-byte header, additive byte-sum check
            -> UpdateFirmware (0x48FBE4) byte-sum check again, dispatch on type
                -> FWprogram (0x48FACC)  loader-version compare
                    -> SPI_WriteFlash_OverLap (0x35EA88)
                        -> EraseSector (0x35E758) / WriteFlash (0x35E7D8)

Only the *environment* is modelled (each modelled call is printed):
  * host data stream read  0x30ABA0  - fed from the PoC file (24-byte header + data)
  * memory allocator       0x1E9750 / 0x1E8C7C / 0x1E8D10 / 0x1E8E80
  * debug logger           0x35CC14  - formats and prints the vendor format string
  * empty log stub         0x1EA690  - prints the text handed to the stub
  * SPI flash primitives   0x35E5B8 / 0x35E758 / 0x35E7D8 - 16 MiB array holding the
                                       vendor image (the boot loader's version record
                                       read by ReadBootVerNum therefore is genuine)
  * job/device-state gates called by firmware_Update - "idle device" answers; none of
                                       them takes a credential or inspects the stream
  * panel/UI helpers called after the write - no-ops

usage: emu_update_firmware.py <main.bin> <1.25.brn> <stream.bin> [--ram-exec]
"""
import argparse
import re
import struct
import sys
from pathlib import Path

from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED, UcError,
                     UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR)

FIRMWARE_UPDATE = 0x34C18C
READ_STREAM = 0x30ABA0
LOG = 0x35CC14
LOG_NOP = 0x1EA690
MALLOC = (0x1E9750, 0x1E8C7C)
FREE = (0x1E8D10, 0x1E8E80)
SPI_READ, ERASE, WRITE = 0x35E5B8, 0x35E758, 0x35E7D8
DELAY = 0x2EE0F8
CTX = 0x1A867A4          # update context; +0x60 = update state byte, +0x68 = header
FLASH_SIZE_PTR = 0x11BF278
# functions firmware_Update calls before touching the stream (see disassembly):
STATE_GATES = {0x34A9F8: 0, 0x3357D4: 0, 0x34FB50: 0, 0x299EF8: 0, 0x2227BC: 0,
               0x1F7BC0: 1, 0x1F7C7C: 1, 0x238390: 0, 0x343F24: 0}
UI_HELPERS = (0x31E188, 0x3425BC, 0x34BAF8, 0x2D5CC8, 0x1E283C, 0x342A28)
SLEEP = 0x2EB530            # wait called from firmware_Update's download-timeout loop
AFTER_TIMEOUT = 0x309B50    # called once the download timeout has elapsed
DMA_CMD = 0xF008801C        # memory-controller DMA: src @+0x10, dst @+0x14, len @+0x18, cmd @+0x1c
# OS/arch services used by BIOSfirmwareExecute (0x48f720); modelled as no-ops
OS_STUBS = {0x1EB08C: "interrupt mask", 0x1ECBE0: "interrupt controller reconfiguration",
            0x1EB0CC: "arch service", 0x1EB028: "cache service", 0x1EB054: "arch service"}

RAM_BASE, RAM_SIZE = 0, 0x02000000      # application image + globals (32 MiB)
HEAP = 0x02000000                        # scratch heap
STACK_TOP = 0x02FF0000
SENTINEL = 0x03FFF000                    # return address of the emulated call
ATTACK_RAM = 0x02800000                  # where the 0xD1 section asks to be loaded

FMT = re.compile(r"%([-+ #0]*)(\d*)(?:hh|h|ll|l)?([sdiuxXpc%])")


class Emu:
    def __init__(self, main_bin, brn, verbose=True):
        self.out = []
        self.verbose = verbose
        img = Path(main_bin).read_bytes()
        self.flash = bytearray(Path(brn).read_bytes()[24:].ljust(0x1000000, b"\xff"))
        self.flash0 = bytes(self.flash)
        self.heap = HEAP
        self.stream = b""
        self.pos = 0
        self.stop_reason = None
        self.ram_exec_hit = False
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        uc = self.uc
        uc.mem_map(RAM_BASE, RAM_SIZE)
        uc.mem_write(RAM_BASE, img)
        uc.mem_map(HEAP, 0x01000000)
        uc.mem_map(SENTINEL & ~0xFFF, 0x1000)
        uc.hook_add(UC_HOOK_CODE, self.at_sentinel, begin=SENTINEL, end=SENTINEL)
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, self.unmapped)
        for addr in STATE_GATES:
            uc.hook_add(UC_HOOK_CODE, self.gate, begin=addr, end=addr)
        for addr in UI_HELPERS:
            uc.hook_add(UC_HOOK_CODE, self.ui, begin=addr, end=addr)
        for addr in MALLOC:
            uc.hook_add(UC_HOOK_CODE, self.malloc, begin=addr, end=addr)
        for addr in FREE:
            uc.hook_add(UC_HOOK_CODE, self.nop0, begin=addr, end=addr)
        uc.hook_add(UC_HOOK_CODE, self.read_stream, begin=READ_STREAM, end=READ_STREAM)
        uc.hook_add(UC_HOOK_CODE, self.logger, begin=LOG, end=LOG)
        uc.hook_add(UC_HOOK_CODE, self.log_nop, begin=LOG_NOP, end=LOG_NOP)
        uc.hook_add(UC_HOOK_CODE, self.spi_read, begin=SPI_READ, end=SPI_READ)
        uc.hook_add(UC_HOOK_CODE, self.spi_erase, begin=ERASE, end=ERASE)
        uc.hook_add(UC_HOOK_CODE, self.spi_write, begin=WRITE, end=WRITE)
        uc.hook_add(UC_HOOK_CODE, self.delay, begin=DELAY, end=DELAY)
        uc.hook_add(UC_HOOK_CODE, self.sleep, begin=SLEEP, end=SLEEP)
        uc.hook_add(UC_HOOK_CODE, self.after_timeout, begin=AFTER_TIMEOUT, end=AFTER_TIMEOUT)
        # 0xD1 path: OS/arch services around BIOSfirmwareExecute + the memory
        # controller DMA the vendor trampoline (0x48fdc0) uses to copy the section
        uc.mem_map(0xF0000000, 0x0100000)          # interrupt controller, DDR ctrl, DMA regs
        for addr in OS_STUBS:
            uc.hook_add(UC_HOOK_CODE, self.os_stub, begin=addr, end=addr)
        uc.hook_add(UC_HOOK_CODE, self.stack_top, begin=0x1EAF20, end=0x1EAF20)
        uc.hook_add(UC_HOOK_MEM_WRITE, self.dma_write, begin=DMA_CMD, end=DMA_CMD)
        uc.hook_add(UC_HOOK_MEM_READ, self.dma_read, begin=DMA_CMD, end=DMA_CMD)

    # ---- helpers
    def say(self, text):
        self.out.append(text)
        if self.verbose:
            print(text)

    def ret(self, value=0):
        uc = self.uc
        uc.reg_write(UC_ARM_REG_R0, value & 0xFFFFFFFF)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def cstr(self, addr, maxlen=256):
        buf = b""
        try:
            while len(buf) < maxlen:
                c = self.uc.mem_read(addr + len(buf), 1)
                if c == b"\0":
                    break
                buf += c
        except UcError:
            pass
        return buf.decode("latin1")

    def args(self, fmt, n):
        uc = self.uc
        vals = [uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R2), uc.reg_read(UC_ARM_REG_R3)]
        sp = uc.reg_read(UC_ARM_REG_SP)
        for i in range(max(0, n - 3)):
            vals.append(struct.unpack("<I", uc.mem_read(sp + 4 * i, 4))[0])
        return vals

    def format(self, addr):
        fmt = self.cstr(addr)
        n = len([m for m in FMT.finditer(fmt) if m.group(3) != "%"])
        vals = self.args(fmt, n)
        it = iter(vals)

        def sub(m):
            flag, width, conv = m.groups()
            if conv == "%":
                return "%"
            v = next(it)
            if conv == "s":
                s = self.cstr(v)
            elif conv in "di":
                s = str(struct.unpack("<i", struct.pack("<I", v & 0xFFFFFFFF))[0])
            elif conv == "u":
                s = str(v & 0xFFFFFFFF)
            elif conv in "xX":
                s = format(v & 0xFFFFFFFF, conv)
            elif conv == "p":
                s = "0x%08x" % (v & 0xFFFFFFFF)
            else:
                s = chr(v & 0xFF)
            if width:
                if "0" in flag and conv in "xXd":
                    s = s.rjust(int(width), "0")
                elif "-" in flag:
                    s = s.ljust(int(width))
                else:
                    s = s.rjust(int(width))
            return s
        return FMT.sub(sub, fmt).rstrip("\n")

    # ---- hooks
    def at_sentinel(self, uc, address, size, ud):
        uc.emu_stop()

    def unmapped(self, uc, access, address, size, value, ud):
        self.stop_reason = "unmapped memory access at 0x%08x (pc=0x%08x)" % (address, uc.reg_read(UC_ARM_REG_PC))
        uc.emu_stop()
        return False

    def gate(self, uc, address, size, ud):
        v = STATE_GATES[address]
        self.say("[model]  state gate @0x%08x -> %d  (idle device; no credential involved)" % (address, v))
        self.ret(v)

    def ui(self, uc, address, size, ud):
        self.say("[model]  panel/UI helper @0x%08x -> no-op" % address)
        self.ret(0)

    def nop0(self, uc, address, size, ud):
        self.ret(0)

    def malloc(self, uc, address, size, ud):
        n = uc.reg_read(UC_ARM_REG_R0)
        p = self.heap
        self.heap += (n + 15) & ~15
        self.say("[model]  malloc(%d) @0x%08x -> 0x%08x" % (n, address, p))
        self.ret(p)

    def read_stream(self, uc, address, size, ud):
        dst, n = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
        chunk = self.stream[self.pos:self.pos + n]
        if chunk:
            uc.mem_write(dst, chunk)
        start, self.pos = self.pos, self.pos + len(chunk)
        # the vendor read primitive returns 0 on success and the number of bytes
        # still missing when the stream ends (0x30ac1c: return r5 = len - copied)
        short = n - len(chunk)
        self.say("[stream] host data read(%d bytes into 0x%08x) -> %d bytes copied from stream offset 0x%x..0x%x, returns %d%s"
                 % (n, dst, len(chunk), start, self.pos, short, "" if not short else "  (stream exhausted)"))
        self.ret(short)

    def logger(self, uc, address, size, ud):
        self.say("[vendor logger 0x35cc14] " + self.format(uc.reg_read(UC_ARM_REG_R0)))
        self.ret(0)

    def log_nop(self, uc, address, size, ud):
        self.say("[vendor log via empty stub 0x1ea690] " + self.format(uc.reg_read(UC_ARM_REG_R0)))
        self.ret(0)

    def spi_read(self, uc, address, size, ud):
        off, dst, n = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        uc.mem_write(dst, bytes(self.flash[off:off + n]))
        self.say("[flash model] SPI_ReadFlash(offset=0x%x, %d bytes) -> %s" % (off, n, bytes(self.flash[off:off + n]).hex(" ")))
        self.ret(0)

    def spi_erase(self, uc, address, size, ud):
        sector = uc.reg_read(UC_ARM_REG_R0)
        self.flash[sector:sector + 0x1000] = b"\xff" * 0x1000
        self.say("[flash model] EraseSector(0x%08x)   <- called by vendor SPI_WriteFlash_OverLap" % sector)
        self.ret(0)

    def spi_write(self, uc, address, size, ud):
        off, src, n = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        data = bytes(uc.mem_read(src, n))
        self.flash[off:off + n] = data
        self.say("[flash model] WriteFlash(offset=0x%08x, %d bytes) by vendor SPI_WriteFlash_OverLap; data starts %r"
                 % (off, n, data[:22]))
        self.ret(0)

    def sleep(self, uc, address, size, ud):
        # firmware_Update loops "while (ctx[0x64] == 0) wait()" until the receive
        # timeout timer fires (about 60 s on the device).  Model one tick and
        # let the timer flag show up.
        uc.mem_write(CTX + 0x64, b"\x01")
        self.say("[model]  wait @0x2eb530: one timer tick; receive-timeout flag ctx[0x64] set (device: ~60 s)")
        self.ret(0)

    def after_timeout(self, uc, address, size, ud):
        self.say("[model]  post-timeout cleanup @0x309b50 -> no-op")
        self.ret(0)

    def os_stub(self, uc, address, size, ud):
        self.say("[model]  OS/arch service @0x%08x (%s) -> no-op" % (address, OS_STUBS[address]))
        self.ret(0)

    def stack_top(self, uc, address, size, ud):
        # the real function derives the RAM size from DDR controller registers
        self.say("[model]  stack/RAM top @0x1eaf20 -> 0x%08x" % STACK_TOP)
        self.ret(STACK_TOP)

    def dma_write(self, uc, access, address, size, value, ud):
        if not value & 1:
            return
        src, dst, n = (struct.unpack("<I", uc.mem_read(DMA_CMD - 12 + 4 * i, 4))[0] for i in range(3))
        data = bytes(uc.mem_read(src, n))
        uc.mem_write(dst, data)
        self.dma_status = 0
        self.say("[DMA model] memory-controller DMA: copied %d bytes 0x%08x -> 0x%08x (first 8: %s)"
                 % (n, src, dst, data[:8].hex(" ")))

    def dma_read(self, uc, access, address, size, value, ud):
        uc.mem_write(DMA_CMD, struct.pack("<I", getattr(self, "dma_status", 0)))

    def delay(self, uc, address, size, ud):
        self.stop_reason = "vendor code entered the endless 'wait for power cycle' delay loop at 0x34bff0 (delay(%d))" % uc.reg_read(UC_ARM_REG_R0)
        uc.emu_stop()

    # ---- run
    def run(self, stream, ram_exec=False):
        uc = self.uc
        self.stream, self.pos = stream, 0
        hook_exec = None
        if ram_exec:
            def hit(u, address, size, ud):
                self.ram_exec_hit = True
                code = bytes(u.mem_read(address, 8)).hex(" ")
                self.say("[trace]  PC = 0x%08x  <-- vendor code now executes the attacker-supplied section (bytes %s)" % (address, code))
                u.emu_stop()
            hook_exec = uc.hook_add(UC_HOOK_CODE, hit, begin=ATTACK_RAM, end=ATTACK_RAM)
        uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
        uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
        uc.reg_write(UC_ARM_REG_LR, SENTINEL)
        uc.reg_write(UC_ARM_REG_R0, CTX)
        err = None
        try:
            uc.emu_start(FIRMWARE_UPDATE, SENTINEL + 4, timeout=120_000_000)
        except UcError as e:
            err = "%s (pc=0x%08x)" % (e, uc.reg_read(UC_ARM_REG_PC))
        if hook_exec is not None:
            uc.hook_del(hook_exec)
        r0 = uc.reg_read(UC_ARM_REG_R0)
        state = self.uc.mem_read(CTX + 0x60, 4)
        self.say("[result] firmware_Update returned 0x%08x; update state byte [0x1a867a4+0x60] = 0x%02x"
                 % (r0, state[0]))
        if err:
            self.say("[result] emulation error: " + err)
        if self.stop_reason:
            self.say("[result] " + self.stop_reason)
        changed = [i for i in range(0, len(self.flash), 0x1000) if self.flash[i:i + 0x1000] != self.flash0[i:i + 0x1000]]
        if changed:
            lo, hi = min(changed), max(changed) + 0x1000
            self.say("[result] emulated flash changed in %d sector(s): 0x%08x-0x%08x; now starts with %r"
                     % (len(changed), lo, hi, bytes(self.flash[lo:lo + 22])))
        else:
            self.say("[result] emulated flash unchanged")
        return r0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("main_bin")
    ap.add_argument("brn")
    ap.add_argument("stream")
    ap.add_argument("--ram-exec", action="store_true", help="stop when PC reaches the section's load address")
    a = ap.parse_args()
    stream = Path(a.stream).read_bytes()
    magic, w1, chk, size, load, target = struct.unpack_from("<6I", stream, 0)
    real = sum(stream[24:24 + size]) & 0xFFFFFFFF
    print("== stream %s: %d bytes" % (Path(a.stream).name, len(stream)))
    print("   header: magic=%s type=0x%02X id=0x%02X checksum=0x%08X size=0x%X load=0x%08X target=0x%08X"
          % (stream[:4].hex(" "), stream[4], stream[7], chk, size, load, target))
    print("   data byte sum = 0x%08X -> %s" % (real, "== header checksum" if real == chk else "!= header checksum"))
    e = Emu(a.main_bin, a.brn)
    print("[flash model] 16 MiB flash holds the vendor image; boot loader version record at 0x58 = %s"
          % bytes(e.flash[0x58:0x5C]).hex(" "))
    e.run(stream, a.ram_exec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
