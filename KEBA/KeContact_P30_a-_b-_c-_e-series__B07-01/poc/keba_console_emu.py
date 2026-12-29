#!/usr/bin/env python3
"""keba_console_emu.py -- CPU emulation (Unicorn engine, ARM Cortex-M4F core = qemu-system-arm's TCG
Cortex-M4 model) of the UNMODIFIED KEBA KeContact P30 3.11.84 application image, driving the vendor's
own UDP service-console code path:

  lwIP UDP recv callback 0x670ac -> cmd_submit() 0x3a91c        (called here with a real datagram payload)
  task loop 0x158e4             -> console_process() 0x3a960    (gate: mode flag / privileged flag)
                                -> dispatch() 0x698fc            (command table RAM 0x20035bf0, strcmp loop)
                                -> handler(argc, argv)          (setboot 0x3f896, upd 0x3f2c0, ...)
                                -> reply builder 0x40174        ("TCH-OK " / "TCH-ERR" + text -> 0x200326d4)

Nothing in the image is patched.  The firmware's own reset-time scatter loader (0x69b80) builds the RAM
image first, so every global has the value it has on the device after reset.  TM4C129 peripherals are
answered by a small register model; TI boot-ROM API calls are logged and return 0.

usage: keba_console_emu.py IMAGE [--script FILE] [--full-boot-probe]
"""
import argparse, collections, hashlib, struct, sys
import unicorn as U
try:
    from unicorn.arm_const import UC_CPU_ARM_CORTEX_M4
except ImportError:
    UC_CPU_ARM_CORTEX_M4 = None
from unicorn import arm_const as AC

BASE = 0x10000                      # image VA = file offset + 0x10000 (application linked at flash 0x10000)
FLASH = (0x00000000, 0x00080000)    # 512 KiB flash; 0x0-0xFFFF (bootloader) is not shipped and stays zero
SRAM = (0x20000000, 0x20040000)     # 256 KiB SRAM
EPI = (0xC0000000, 0xC0400000)      # EPI external memory (mapped on first touch)
ROMTAB = (0x01000000, 0x01001000)   # TI boot-ROM API table (pointers) -- not part of the update package
ROMFN = (0x01001000, 0x01002000)    # stub area for the ROM API functions themselves
STOP = 0x00008000                   # return trampoline inside the zeroed (not shipped) bootloader area

CMD_SUBMIT = 0x3A91C
CONSOLE_PROCESS = 0x3A960
DISPATCH = 0x698FC
REPLY_APPEND = 0x40174
SCATTERLOAD = 0x69B80
UDP_CB = 0x670AC
UDP_INIT = 0x67234
REPLY_SEND = 0x670DA              # console_send(): copies the reply text into a pbuf for udp_sendto
G_TICK = 0x200368C0                # millisecond tick counter read by the firmware time base 0x51f38

G_PRIV = 0x200364E4       # privileged-console flag: non-whitelisted commands are dispatched only if != 0
G_MODE = 0x20036540       # update mode: if != 0 only "upd " / "sf " commands reach the dispatcher
G_BUF = 0x20035F8C        # console line buffer (max 0x12b bytes)
G_REPLY = 0x200326D4      # reply text buffer filled by the reply builder 0x40174
G_LASTCTX = 0x2003654C    # ctx of the last datagram (pointer to the sender's IPv4 address)
G_REPLYCTX = 0x20036548
G_ARGN, G_ARGN2, G_ARGN3 = 0x20032BB4, 0x20032BB8, 0x20032BBC   # strtol() results of argv[1..3]
G_UPDFRAME = 0x20032100   # upd frame {u32 len; u8 data[52]}
G_UPDCNT = 0x200364E0     # expected update block number
G_UPDBLK = 0x20032BBC
G_CONSON = 0x20036AB4     # console enabled (set to 1 by the UDP console init 0x67234)
G_UDPPORT = 0x20036AB8    # bound UDP port of the console (RAM constant read by 0x67234)
SLOT_BASE = 0x2002C680    # command slots: base + id*0x4c + param*4
CMDSLOT = lambda cid, p: SLOT_BASE + cid * 0x4C + p * 4

HANDLERS = {0x3B5E0: "pw", 0x3B4F0: "pr", 0x3B754: "table", 0x3B119: "ena", 0x3B1D4: "curr", 0x3AAD8: "report",
            0x3B2A8: "output", 0x3B374: "x2", 0x3B3DC: "x2src", 0x3B452: "x2waittime", 0x3B8D8: "sf", 0x3C140: "plc",
            0x3C280: "failsafe", 0x3C46E: "aux", 0x3F568: "unlock", 0x3F5C4: "meterupdates", 0x3F674: "setip/setmask",
            0x3F83C: "setntp", 0x3F896: "setboot", 0x3F964: "display", 0x3FB44: "midled", 0x3B080: "qareport",
            0x3FC58: "i", 0x3FCA4: "echo", 0x3FCDC: "tchDebug", 0x3FDB8: "emv", 0x3C504: "start/stop",
            0x3C628: "currtime", 0x3C766: "setenergy", 0x3C6BC: "disabletime", 0x3C718: "setdatetime",
            0x3C858: "midreport", 0x3CA00: "simLoad", 0x3CAA0: "simVolt", 0x3EAA6: "canpr", 0x3EB34: "canpw",
            0x3ECAE: "canbr", 0x3ED0C: "canbw", 0x3CBA4: "can", 0x3CE2C: "cpld", 0x3CFBC: "ssi", 0x3D0C4: "ser",
            0x3DBF0: "calib", 0x3EDD4: "sign", 0x3F00C: "crypt", 0x40E84: "rfid", 0x3F2C0: "upd", 0x3FC3C: "h"}

UART_BASES = tuple(0x40008000 + 0x1000 * i for i in range(8))


class Board:
    """Minimal TM4C129 register model: SYSCTL (PLL locked, peripherals ready), flash controller (idle),
    UART (TX idle / RX empty), EEPROM (done).  Other registers keep their last written value."""

    def __init__(self):
        self.shadow = {}
        self.uart = bytearray()
        self.n = 0
        self.pages = collections.Counter()

    def access(self, addr, size, wval, write):
        self.n += 1
        self.pages[addr & ~0xFFFF] += 1
        if 0x42000000 <= addr < 0x44000000:                      # bit-band alias
            off = addr - 0x42000000
            real, bit = 0x40000000 + (off >> 5), (off >> 2) & 31
            if write:
                v = self.access(real, 4, None, False)
                return self.access(real, 4, (v | (1 << bit)) if (wval & 1) else (v & ~(1 << bit)), True)
            return (self.access(real, 4, None, False) >> bit) & 1
        a, old = addr & ~3, self.shadow.get(addr & ~3, 0)
        if write:
            sh = 8 * (addr & 3)
            mask = ((1 << (8 * size)) - 1) << sh
            self.shadow[a] = (old & ~mask & 0xFFFFFFFF) | ((wval << sh) & mask)
            if (addr & 0x3F) == 0 and any(addr & 0xFFFFF000 == b for b in UART_BASES):
                self.uart += bytes([wval & 0xFF])
            return None
        val = (old >> (8 * (addr & 3))) & ((1 << (8 * size)) - 1)
        off = addr & 0xFFFFF
        if 0x400FE000 <= addr < 0x400FF000:                      # SYSCTL
            if (off & 0xFFF) in (0x010, 0x018, 0x050, 0x058):
                val |= 0x60                                     # PLLLRIS | MOSCPUPRIS
            if 0xE00 <= (off & 0xFFF) < 0xF00:
                val = 0xFFFFFFFF                                 # PR*: peripheral ready
        elif 0x400FD000 <= addr < 0x400FE000 and (off & 0xFFF) == 0x008:
            val &= ~1                                            # FMC: no erase/write in progress
        elif any(addr & 0xFFFFF000 == b for b in UART_BASES) and (off & 0x3F) in (0x018, 0x01C):
            val = 0x90                                           # UARTFR: TXFE | RXFE
        elif any(addr & 0xFFFFF000 == b for b in UART_BASES) and (off & 0x3F) in (0x03C, 0x040):
            val = 0                                              # UARTRIS / UARTMIS
        elif 0x400AF000 <= addr < 0x400B0000 and (off & 0xFFF) in (0x018, 0x020):
            val = 0                                              # EEDONE / EESUPP
        return val


def getv(v):
    """value argument of an invalid-memory hook (int, or ctypes byref / pointer depending on the binding)."""
    if isinstance(v, int):
        return v
    try:
        return v.value
    except AttributeError:
        return v[0]


def setv(v, x):
    try:
        v.value = x
    except AttributeError:
        v[0] = x


class Emu:
    def __init__(self, image):
        self.img = open(image, "rb").read()
        self.board = Board()
        u = self.ctl = U.Uc(U.UC_ARCH_ARM, U.UC_MODE_THUMB)
        u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        u.mem_map(FLASH[0], FLASH[1] - FLASH[0])
        u.mem_map(SRAM[0], SRAM[1] - SRAM[0])
        u.mem_map(ROMTAB[0], ROMTAB[1] - ROMTAB[0])
        u.mem_map(ROMFN[0], ROMFN[1] - ROMFN[0])
        u.mem_map(EPI[0], EPI[1] - EPI[0])
        u.mem_write(BASE, self.img)
        # model-backed regions: reads are answered from the register model just before the load, stores are
        # fed into the model just after the store
        for base, size, kind in ((0x40000000, 0x00100000, "periph"), (0x42000000, 0x02000000, "periph-bb"),
                                 (0x22000000, 0x02000000, "sram-bb"), (0xE000E000, 0x00001000, "scb")):
            u.mem_map(base, size)
            u.hook_add(U.UC_HOOK_MEM_READ, self._pre_read, user_data=kind, begin=base, end=base + size - 1)
            u.hook_add(U.UC_HOOK_MEM_WRITE, self._post_write, user_data=kind, begin=base, end=base + size - 1)
        u.hook_add(U.UC_HOOK_MEM_UNMAPPED, self._unmapped)
        u.hook_add(U.UC_HOOK_MEM_FETCH_UNMAPPED, self._fetch_unmapped)
        u.hook_add(U.UC_HOOK_INTR, self._intr)
        u.hook_add(U.UC_HOOK_MEM_READ, self._romtab_read, begin=ROMTAB[0], end=ROMTAB[1] - 1)
        u.hook_add(U.UC_HOOK_CODE, self._rom_call, begin=ROMFN[0], end=ROMFN[1] - 1)
        self.events = []
        self.rom_calls = collections.Counter()
        self.errors = []
        self.nmark = {}
        self.extra = {0x3A982: "MODEGATE", 0x3AA28: "GATE", 0x3AA2E: "console_process: command passes the gate -> dispatch()",
                      0x3AA6C: "console_process: command DROPPED (update mode accepts only 'upd ' and 'sf ')",
                      0x3BF38: "SFCODE", 0x3BF5E: "SFCMP", 0x3BF68: "sf 7099: match, but the flag was already 1 -> cleared (toggle)",
                      0x3BF74: "sf 7099: match -> privileged mode switched ON (reply 'Hi tch')",
                      0x3BF7A: "sf 7099: firmware store: privileged flag 0x200364e4 := 1", 0x3BF96: "sf 7099: print 'done'"}
        for a in [DISPATCH, REPLY_APPEND, CMD_SUBMIT, CONSOLE_PROCESS, UDP_CB, REPLY_SEND] + list(HANDLERS) + list(self.extra):
            self.nmark[a] = 0
            u.hook_add(U.UC_HOOK_CODE, self._enter, user_data=a, begin=a, end=a)
        self.sp0, self.pc0 = struct.unpack_from("<II", self.img, 0)
        try:
            u.reg_write(getattr(AC, "UC_ARM_REG_CPACR"), 0x00F00000)   # enable CP10/CP11 (FPU)
        except Exception:
            pass
        self.sp = self.sp0
        self._romtab = {}

    # ---- helpers -----------------------------------------------------------
    def u32(self, a):
        return struct.unpack("<I", self.ctl.mem_read(a, 4))[0]

    def u16(self, a):
        return struct.unpack("<H", self.ctl.mem_read(a, 2))[0]

    def cstr(self, a, maxlen=700):
        """NUL-terminated string at a (invalid addresses yield '')."""
        b = bytearray()
        try:
            chunk = bytes(self.ctl.mem_read(a & 0xFFFFFFFF, min(maxlen, 0x100)))
        except U.UcError:
            return ""
        for c in chunk:
            if c == 0:
                break
            b.append(c)
        return bytes(b).decode("latin1")

    # ---- hooks -------------------------------------------------------------
    def _enter(self, u, addr, size, user):
        R = lambda n: u.reg_read(getattr(AC, "UC_ARM_REG_R%d" % n))
        if addr == 0x3A982:
            self.events.append("console_process 0x3a982: update-mode flag 0x20036540 = %d" % self.u32(G_MODE))
            return
        if addr == 0x3AA28:
            p = self.u32(G_PRIV)
            self.events.append("console_process 0x3aa28: privileged flag 0x200364e4 = %d -> %s" % (
                p, "command is dispatched" if p else "command is silently dropped: no dispatch(), no handler, no reply"))
            return
        if addr == 0x3BF38:
            self.events.append("sf 7099 (0x3bf38): code = (uptime_ms / 10000) %% 1000 + 2, tick counter 0x200368c0 = %d" % self.u32(G_TICK))
            return
        if addr == 0x3BF5E:
            self.events.append("sf 7099 (0x3bf5e): compare argv[2] = %d with code = %d -> %s" % (R(0), R(1), "MATCH" if R(0) == R(1) else "no match"))
            return
        if addr == REPLY_SEND:
            text = self.cstr(R(0))
            self.replies.append(text)
            self.events.append("reply text handed to the UDP reply sender 0x670da: %r" % text)
            return
        if addr in self.extra:
            self.events.append(self.extra[addr])
            return
        if addr == DISPATCH:
            raw = bytes(u.mem_read(G_BUF, getattr(self, "cur_len", 0))).replace(b"\0", b" ")
            self.events.append("dispatch() 0x698fc: tokenise + strcmp loop over command table 0x20035bf0 for %r" % raw.decode("latin1"))
        elif addr == REPLY_APPEND:
            a, b = self.cstr(R(0)), self.cstr(R(1))
            if a == "%s%s" and b and b.isprintable() and self.cstr(R(2)).isprintable():
                self.events.append("   reply builder 0x40174('%s%s', %r, %r)" % (a, b, b, self.cstr(R(2))))
        elif addr == UDP_CB:
            self.events.append("lwIP receive callback 0x670ac(arg, pcb, p = {payload, len = %d}, addr = %s, port)" % (
                self.u16(0x2003D20A), ".".join(str(b) for b in bytes(u.mem_read(R(3), 4)))))
        elif addr in (CMD_SUBMIT, CONSOLE_PROCESS):
            self.events.append("%s 0x%05x" % ("cmd_submit()" if addr == CMD_SUBMIT else "console_process()", addr))
        else:
            self.events.append("handler '%s' entered (0x%x)" % (HANDLERS[addr], addr))

    def _pre_read(self, u, access, address, size, value, kind):
        if kind == "periph" or kind == "periph-bb":
            v = self.board.access(address, size, 0, False)
        elif kind == "sram-bb":                                    # SRAM bit-band alias
            off = address - 0x22000000
            real, bit = SRAM[0] + (off >> 5), (off >> 2) & 31
            cur = struct.unpack("<I", u.mem_read(real & ~3, 4))[0]
            v = (cur >> (8 * (real & 3) + bit)) & 1
        else:                                                      # SCB / NVIC / SysTick
            v = 0
        u.mem_write(address, v.to_bytes(4, "little")[:size])

    def _post_write(self, u, access, address, size, value, kind):
        if kind == "periph" or kind == "periph-bb":
            self.board.access(address, size, value, True)
        elif kind == "sram-bb":
            off = address - 0x22000000
            real, bit = SRAM[0] + (off >> 5), (off >> 2) & 31
            w = struct.unpack("<I", u.mem_read(real & ~3, 4))[0]
            sh = 8 * (real & 3)
            byte = (w >> sh) & 0xFF
            byte = (byte | (1 << bit)) if (value & 1) else (byte & ~(1 << bit))
            u.mem_write(real & ~3, struct.pack("<I", (w & ~(0xFF << sh)) | (byte << sh)))

    def _unmapped(self, u, access, address, size, value, user):
        """Access outside every modelled region: map a zero page so the firmware continues, and record it."""
        pc = u.reg_read(AC.UC_ARM_REG_PC)
        self.errors.append("%s addr=%08x size=%d pc=%08x (mapped as zero page)" % ("WRITE" if access != U.UC_MEM_READ else "READ", address, size, pc))
        try:
            u.mem_map(address & ~0xFFFF, 0x10000)
        except U.UcError:
            pass
        return True

    def _fetch_unmapped(self, u, access, address, size, value, user):
        pc = u.reg_read(AC.UC_ARM_REG_PC)
        self.errors.append("FETCH-UNMAPPED addr=%08x size=%d pc=%08x" % (address, size, pc))
        u.emu_stop()
        return False

    def _intr(self, u, intno, user):
        pc = u.reg_read(AC.UC_ARM_REG_PC)
        self.errors.append("EXCEPTION %d at pc=%08x" % (intno, pc))
        u.emu_stop()

    def _romtab_read(self, u, access, address, size, value, user):
        if address not in self._romtab:                            # every table slot -> its own stub
            self._romtab[address] = ROMFN[0] + 4 * (len(self._romtab) + 1)
            u.mem_write(self._romtab[address], struct.pack("<H", 0x2000))      # movs r0, #0
        u.mem_write(address, struct.pack("<I", self._romtab[address]))

    def _rom_call(self, u, addr, size, user):
        slot = [k for k, v in self._romtab.items() if v == addr]
        self.rom_calls[slot[0] if slot else addr] += 1
        self.events.append("ROM_API(table_slot=%#x) -> 0" % (slot[0] if slot else addr))

    # ---- firmware calls ----------------------------------------------------
    def _start(self, addr, args=(), count=60_000_000):
        u = self.ctl
        u.reg_write(AC.UC_ARM_REG_SP, self.sp & ~7)
        u.reg_write(AC.UC_ARM_REG_LR, STOP | 1)
        for i, a in enumerate(args):
            u.reg_write(getattr(AC, "UC_ARM_REG_R%d" % i), a & 0xFFFFFFFF)
        u.reg_write(AC.UC_ARM_REG_XPSR, 0x01000000)
        err = None
        try:
            u.emu_start(addr | 1, STOP, 0, count)
        except U.UcError as e:
            err = e
        self.sp = u.reg_read(AC.UC_ARM_REG_SP)
        return u.reg_read(AC.UC_ARM_REG_R0), u.reg_read(AC.UC_ARM_REG_PC), err

    def scatter_load(self):
        """Run the firmware's own scatter loader exactly as its C library start-up does."""
        return self._start(SCATTERLOAD, count=2_000_000)

    def datagram(self, payload, src_ip):
        """Deliver one UDP datagram exactly as lwIP does: the console's receive callback (0x670ac, registered by
        0x67234 with udp_recv) is entered as  cb(arg, pcb, p, addr, port)  with a pbuf {next, payload, tot_len,
        len} holding the datagram; then one pass of the console task loop (0x158e4) runs console_process()."""
        u = self.ctl
        data = payload.encode() if isinstance(payload, str) else payload
        u.mem_write(0x2003E000, struct.pack(">I", src_ip))          # ip_addr_t (IPv4, network order) of the sender
        u.mem_write(0x2003D000, data + b"\0")                        # p->payload
        u.mem_write(0x2003D200, struct.pack("<IIHHBBH", 0, 0x2003D000, len(data), len(data), 0, 0, 1))   # struct pbuf
        u.mem_write(0x2003A000, b"\0" * 0x800)                        # reply text buffer (allocated by app init on the device)
        u.mem_write(0x20034E7C, struct.pack("<I", 0x2003A000))
        self.cur_len = len(data)
        self.events, self.errors, self.replies = [], [], []
        r_cb, _, err1 = self._start(UDP_CB, (0, 0x2003D400, 0x2003D200, 0x2003E000), count=4_000_000)
        r_proc, pc, err2 = self._start(CONSOLE_PROCESS, count=80_000_000)
        return dict(payload=data, cb=r_cb, ret=r_proc, reply=self.cstr(0x2003A000), replies=list(self.replies), events=list(self.events),
                    errors=list(self.errors), err=err1 or err2, nmmio=self.board.n,
                    state=dict(priv=self.u32(G_PRIV), mode=self.u32(G_MODE), argn=self.u32(G_ARGN), argn2=self.u32(G_ARGN2),
                               argn3=self.u32(G_ARGN3), slot7_9=self.u32(CMDSLOT(7, 9)), slot7_12=self.u32(CMDSLOT(7, 12)),
                               updcnt=self.u32(G_UPDCNT), updlen=self.u32(G_UPDFRAME),
                               upddata=bytes(self.ctl.mem_read(G_UPDFRAME + 4, 52))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--script", default="")
    ap.add_argument("--src", default="192.168.1.123")
    args = ap.parse_args()
    img_hash = hashlib.sha256(open(args.image, "rb").read()).hexdigest()
    e = Emu(args.image)
    P = lambda s="": print(s, flush=True)
    P("[emu] unicorn %s, core Cortex-M4F (TCG), image sha256 %s" % (U.__version__, img_hash))
    P("[emu] image mapped unmodified at 0x00010000 (%d bytes), SRAM 0x20000000+256K, flash 0x0-0xFFFF (bootloader) = 0" % len(e.img))
    r0, pc, err = e.scatter_load()
    P("[emu] firmware scatter loader 0x69b80: returned to %#x, %d errors" % (pc, len(e.errors)))
    P("[emu] RAM after reset-time init: command table @0x20035bf0 -> {name=%#x '%s', handler=%#x, help='%s'}" % (
        e.u32(0x20035BF0), e.cstr(e.u32(0x20035BF0)), e.u32(0x20035BF4), e.cstr(e.u32(0x20035BF8))))
    P("[emu]   privileged-console flag @0x200364e4 = %d, update-mode flag @0x20036540 = %d, console enabled @0x20036ab4 = %d" % (
        e.u32(G_PRIV), e.u32(G_MODE), e.u32(G_CONSON)))
    P("[emu]   reply strings: %#x -> %r, %#x -> %r, %#x -> %r" % (
        e.u32(0x200364EC), e.cstr(e.u32(0x200364EC)), e.u32(0x200364F0), e.cstr(e.u32(0x200364F0)), e.u32(0x200364F4), e.cstr(e.u32(0x200364F4))))
    P("[emu]   UDP console port constant @0x20036ab8 = %d (read by the console init 0x67234 for udp_bind)" % e.u16(G_UDPPORT))
    src = struct.unpack(">I", bytes(int(x) for x in args.src.split(".")))[0]
    cmds = [l.split("#")[0].strip() for l in open(args.script).read().splitlines()] if args.script else []
    cmds = [c for c in cmds if c]
    for payload in cmds:
        res = e.datagram(payload, src)
        st = res["state"]
        P("")
        P("[udp] 192.168.1.123:44444 -> <device>:7090  datagram payload = %r" % payload)
        for ev in res["events"]:
            P("   | %s" % ev)
        P("   replies: %s%s" % (repr(res["replies"]) if res["replies"] else "none",
                                "" if res["replies"] else "   (nothing is sent back for a dropped command)"))
        P("   state: privileged=%d mode=%d cmd-slot[7][9]=%d cmd-slot[7][12]=%#x upd-frame.len=%d upd-frame.data=%s" % (
            st["priv"], st["mode"], st["slot7_9"], st["slot7_12"], st["updlen"], st["upddata"][:min(st["updlen"], 52)].hex()))
        for er in res["errors"]:
            P("   !! %s" % er)
        if res["err"]:
            P("   !! emulator stopped: %s  (pc=%#x)" % (res["err"], e.ctl.reg_read(AC.UC_ARM_REG_PC)))


if __name__ == "__main__":
    main()
