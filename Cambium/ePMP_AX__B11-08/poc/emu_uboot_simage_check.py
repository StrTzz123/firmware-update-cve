#!/usr/bin/env python3
"""Function-level emulation of the vendor U-Boot web-failsafe image check (Unicorn, ARM).

The IPQ807x SoC is not modelled by qemu-system, so the bare-metal bootloader cannot be booted.
Instead the real `openwrt-ipq807x-u-boot.mbn` (U-Boot 2016.01g48a971e, taken from the firmware's
FIT) is mapped at its link address and its own code is executed:

  cambium_simage_check()      @0x4a95d520  - everything the recovery mode verifies before it runs
                                              run_command("setenv imgaddr 0x44000000&&source $imgaddr:script")
  fit_image_check_hashes()    @0x4a924624  - the FIT hash check the `source` command runs on the
                                              `script` sub-image
The uploaded image is placed at 0x44000000 (the HTTP upload buffer of the failsafe server).

Only three library routines are stubbed (they touch hardware / the environment):
  printf @0x4a959110, puts @0x4a921374  -> text captured from the guest's format string + arguments
  getenv @0x4a920cc8                    -> returns the board machid (0x801d080, first entry of the
                                           machid whitelist in flash.scr); NULL for other names
All parsing, CRC-32 and SKU comparison code is the vendor's, executed unmodified.

Usage (iotverify env):
  python emu_uboot_simage_check.py <u-boot.mbn> <image.img>[:label] ... [--machid 801d080]
"""
import hashlib
import struct
import sys

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_INVALID
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, \
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from fit_tool import FIT  # noqa: E402

SIMAGE_CHECK = 0x4A95D520       # cambium_simage_check(void): uses hard-coded FIT address 0x44000000
FIT_CHECK_HASHES = 0x4A924624   # fit_image_check_hashes(fit, image_noffset)
SIMAGE_CHECK_FIRST_INSN = 0xE92D45F0     # push {r4,r5,r6,r7,r8,sl,fp,lr} (function prologue)
FIT_ADDR = 0x44000000
STUBS = {0x4A959110: "printf", 0x4A921374: "puts", 0x4A920CC8: "getenv"}
TRACE = {0x4A923038: "fit_check_format", 0x4A923E88: "fit_image_get_node", 0x4A924018: "fit_image_get_data",
         FIT_CHECK_HASHES: "fit_image_check_hashes"}
STACK_BASE, STACK_TOP = 0x43FF0000, 0x43FFEF00
SCRATCH, RET = 0x43000000, 0x42900000


def load_uboot(path):
    blob = open(path, "rb").read()
    # Elf32_Ehdr: e_phoff @28, e_shoff @32, e_flags @36, then e_ehsize/e_phentsize/e_phnum ... (u16)
    phoff, _shoff, _flags, _ehsize, phentsize, phnum = struct.unpack_from("<3I3H", blob, 28)
    segs = []
    for i in range(phnum):
        p_type, p_off, p_vaddr, _pa, p_filesz, _memsz = struct.unpack_from("<6I", blob, phoff + i * phentsize)
        if p_type == 1:
            segs.append((p_off, p_vaddr, p_filesz))
    (off, vaddr, size), = segs
    return blob[off:off + size], vaddr, size


class Guest:
    def __init__(self, uboot, machid):
        self.code, self.base, self.size = load_uboot(uboot)
        assert struct.unpack_from("<I", self.code, SIMAGE_CHECK - self.base)[0] == SIMAGE_CHECK_FIRST_INSN, \
            "unexpected instruction at cambium_simage_check - wrong U-Boot build?"
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        page = 0x1000
        uc = self.uc
        uc.mem_map(self.base, (self.size + page - 1) & ~(page - 1))
        uc.mem_write(self.base, self.code)
        uc.mem_map(SCRATCH, page)
        uc.mem_map(RET, page)
        uc.mem_map(STACK_BASE, STACK_TOP + 0x100 - STACK_BASE)
        uc.mem_write(SCRATCH, machid.encode() + b"\0")
        self.machid_ptr = SCRATCH
        self.out = []
        for addr in STUBS:
            uc.hook_add(UC_HOOK_CODE, self._stub, begin=addr, end=addr)
        for addr in TRACE:
            uc.hook_add(UC_HOOK_CODE, self._trace, begin=addr, end=addr)
        uc.hook_add(UC_HOOK_MEM_INVALID, self._invalid)

    # -- helpers -----------------------------------------------------------------
    def _cstr(self, addr, maxlen=4096):
        if not addr:
            return "(null)"
        data = b""
        while len(data) < maxlen:
            try:
                chunk = self.uc.mem_read(addr + len(data), 64)
            except UcError:
                break
            data += bytes(chunk)
            if b"\0" in chunk:
                break
        return data.split(b"\0", 1)[0].decode("latin1")

    def _invalid(self, uc, access, address, size, value, user_data):
        self.out.append("!! invalid memory access type=%d address=0x%08x size=%d pc=0x%08x"
                        % (access, address, size, uc.reg_read(UC_ARM_REG_PC)))
        return False

    def _trace(self, uc, address, size, user_data):
        name = TRACE[address]
        r0, r1 = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
        if address == FIT_CHECK_HASHES:
            self.out.append("  -> fit_image_check_hashes(fit=0x%08x, subimage node offset=0x%x)" % (r0, r1))
        else:
            arg = ', "%s"' % self._cstr(r1) if address == 0x4A923E88 else (", node 0x%x" % r1
                                                                     if address == 0x4A924018 else "")
            self.out.append("  -> %s(0x%08x%s)" % (name, r0, arg))

    def _stub(self, uc, address, size, user_data):
        name = STUBS[address]
        r0 = uc.reg_read(UC_ARM_REG_R0)
        if name == "getenv":
            key = self._cstr(r0)
            res = self.machid_ptr if key == "machid" else 0
            self.out.append("  [stub] getenv(\"%s\") -> %s" % (key, self._cstr(res) if res else "NULL"))
            uc.reg_write(UC_ARM_REG_R0, res)
        elif name == "puts":
            self.out.append(self._cstr(r0))
            uc.reg_write(UC_ARM_REG_R0, 0)
        else:
            sp = uc.reg_read(UC_ARM_REG_SP)
            regs = [UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
            idx = [0]

            def nxt():
                i = idx[0]
                idx[0] += 1
                if i < 3:
                    return uc.reg_read(regs[i])
                return struct.unpack("<I", bytes(uc.mem_read(sp + 4 * (i - 3), 4)))[0]

            self.out.append(self.vfprintf(self._cstr(r0), nxt))
            uc.reg_write(UC_ARM_REG_R0, len(self.out[-1]))
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def vfprintf(self, fmt, nxt):
        """minimal AAPCS printf formatter for the conversions the vendor code uses"""
        res, i = [], 0
        while i < len(fmt):
            c = fmt[i]
            if c != "%":
                res.append(c)
                i += 1
                continue
            j = i + 1
            while j < len(fmt) and (fmt[j] in "-+ #0" or fmt[j].isdigit()):
                j += 1
            width = fmt[i + 1:j]
            while j < len(fmt) and fmt[j] in "lhz":
                j += 1
            conv = fmt[j] if j < len(fmt) else ""
            if conv == "%":
                res.append("%")
            elif conv == "s":
                res.append(self._cstr(nxt()))
            elif conv == "c":
                res.append(chr(nxt() & 0xFF))
            elif conv in "di":
                v = nxt()
                res.append(("%" + width + "d") % (v - (1 << 32) if v & 0x80000000 else v))
            elif conv in "uxX":
                res.append(("%" + width + conv) % nxt())
            elif conv == "p":
                res.append("0x%08x" % nxt())
            else:
                res.append(fmt[i:j + 1])
            i = j + 1
        return "".join(res)

    def call(self, entry, r0=0, r1=0):
        uc = self.uc
        uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
        uc.reg_write(UC_ARM_REG_LR, RET)
        uc.reg_write(UC_ARM_REG_R0, r0)
        uc.reg_write(UC_ARM_REG_R1, r1)
        self.out = []
        err = None
        try:
            uc.emu_start(entry, RET, count=200_000_000)
        except UcError as e:
            err = e
        pc = uc.reg_read(UC_ARM_REG_PC)
        ok = pc == RET and err is None
        return uc.reg_read(UC_ARM_REG_R0), ok, (str(err) if err else "")


def run(uboot, image, label, machid):
    blob = open(image, "rb").read()
    fit = FIT(blob)
    g = Guest(uboot, machid)
    g.uc.mem_map(FIT_ADDR, (len(blob) + 0xFFFF) & ~0xFFFF)
    g.uc.mem_write(FIT_ADDR, bytes(blob))
    print("=" * 96)
    print("image %s  label=%s  size=%d  sha256=%s" % (image.rsplit("/", 1)[-1], label, len(blob),
                                                         hashlib.sha256(blob).hexdigest()[:16]))
    names = list(fit.images())
    print("  sub-images: %s" % (", ".join("%s(%d B)" % (n[8:], len(fit.nodes[n].get("data", b""))) for n in names)
                                if len(names) <= 6 else
                                "%d (full vendor layout); script sub-image sha256=%s" % (
                                    len(names), hashlib.sha256(fit.image_data("script")).hexdigest()[:16])))
    rc, ok, err = g.call(SIMAGE_CHECK)
    print("  cambium_simage_check()  -> returned %d%s" % (rc - (1 << 32) if rc & 0x80000000 else rc,
                                                         "  [= image ACCEPTED]" if ok and rc == 0 else
                                                         "  [= image REJECTED]" if ok else "  [aborted: %s pc=?]" % err))
    for line in g.out:
        if line.strip():
            print("      | " + line.replace("\n", " ").rstrip())
    g.out = []
    noff = fit.noff["/images/script"]
    rc2, ok2, err2 = g.call(FIT_CHECK_HASHES, FIT_ADDR, noff)
    # this U-Boot's fit_image_check_hashes() returns 1 when every hash matched, 0 on error
    print("  fit_image_check_hashes(0x%08x, script node 0x%x)  -> returned %d%s" % (
        FIT_ADDR, noff, rc2, "  [= script hash valid, `source` runs it]" if ok2 and rc2 == 1 else
        "  [= script hash BAD, `source` refuses]" if ok2 else "  [aborted: %s]" % err2))
    for line in g.out:
        print("      | " + line.replace("\n", " / ").rstrip())
    return rc == 0 and ok, rc2 == 1 and ok2


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    machid = "801d080"
    if "--machid" in sys.argv:
        machid = sys.argv[sys.argv.index("--machid") + 1]
        args.remove(machid)
    uboot = args[0]
    code, base, size = load_uboot(uboot)
    ver = [s for s in code.split(b"\0") if s.startswith(b"U-Boot 20")]
    print("vendor U-Boot : %s" % uboot.rsplit("/", 1)[-1])
    print("  version     : %s" % (ver[0].decode() if ver else "?"))
    print("  LOAD segment: vaddr 0x%08x size 0x%x, sha256=%s" % (base, size, hashlib.sha256(code).hexdigest()))
    print("  machid (harness environment) = %s ; stubs: %s" % (machid, ", ".join(STUBS.values())))
    results = []
    for spec in args[1:]:
        image, _, label = spec.partition(":")
        results.append((label or image, *run(uboot, image, label, machid)))
    print("=" * 96)
    for label, a, b in results:
        print("%-28s cambium_simage_check=%s  script hash check=%s" % (
            label, "ACCEPT" if a else "REJECT", "PASS" if b else "FAIL"))


if __name__ == "__main__":
    main()
