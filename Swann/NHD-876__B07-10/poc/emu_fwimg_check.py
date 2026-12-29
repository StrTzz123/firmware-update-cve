#!/usr/bin/env python3
"""Function-level emulation (Unicorn, ARM) of the vendor firmware-image checks of
Swann NHD-876 (B07-10, Fullhan FH8856 / RT-Thread flat image `rtthread.bin` @0xA0000000).

The device cannot be booted to its upgrade service in QEMU (see README), so the
vendor's own verification code is executed directly:

  ut_fwimg_upgrade_check_buffer(buf, int *flag) @0xA0164830
      - check the image a network client just uploaded (noodles_cmd_upgrade, 0xA00E31A4):
        pmg container (magic 0x20150422): MD5(buffer+hdr_len, payload_len) == header[0x14:0x24]
  ut_fwimg_verify_image_file(path, const char *md5_text) @0xA0164FB0
      - SD-card path (apl_sd_upgrade, 0xA010A8DC): raw image -> MD5(file) (hex) == Flash.md5 text,
        an EMPTY text is accepted without any digest comparison
  ut_fwimg_check_image_file(path, int *flag) @0xA01647D4   (0xA01647D4 is named by its log string)
      - same-product / partition-layout comparison, yields the partition mask to flash

Only routines that need a live RT-Thread kernel, flash or a file system are stubbed:
  rt_malloc @0xA0004034, rt_free @0xA0004418, rt_kprintf @0xA0006878 (text is captured),
  fopen/fread/fclose @0xA025D384/0xA025D6A4/0xA025CAAC (served from a dictionary of files = the SD card),
  ut_fwimg_read_imginfo @0xA016336C (returns the 0x400-byte header of the stock image = "current flash"),
  get_mtd_info @0xA01662E8 (name -> base offset taken from the stock partition table).
All parsing, MD5, memcmp and strcmp code that runs is the vendor's, unmodified.

Usage (iotverify env):
  python3 -I emu_fwimg_check.py <rtthread.bin> <stock Flash.img> [--sd-dir DIR]
"""
import hashlib
import struct
import sys
import zlib

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_INVALID
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, \
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

BASE = 0xA0000000
IMG_END_WORD = 0x4C                      # flat image stores its own end address here
CHECK_BUFFER = 0xA0164830                # ut_fwimg_upgrade_check_buffer(void *buf, int *flag)
CHECK_BUFFER_FIRST_INSN = 0xE92DD8F0     # push {r4,r5,fp,ip,lr,pc} (2nd instruction)
VERIFY_IMAGE_FILE = 0xA0164FB0           # ut_fwimg_verify_image_file(const char *path, const char *md5_text)
CHECK_IMAGE_FILE = 0xA01647D4            # -> _ut_fwimg_upgrade_check_img_same
CHECK_IMG_SAME = 0xA01635FC
MD5_BUF = 0xA015F40C                     # md5(data, len, out16)
PMG_MAGIC = 0x20150422

SCRATCH, SCRATCH_SIZE = 0xA4000000, 0xC00000      # uploaded image buffers
HEAP, HEAP_SIZE = 0xB0000000, 0x400000            # rt_malloc arena
FILES = 0xB1000000                               # FILE handles
PERSIST = 0xB2000000                             # objects that live for the whole session ("current flash", MTD table)
STACK_BASE, STACK_TOP = 0xA7100000, 0xA7200000
RET = 0xA8000000                                 # fake return address = stop

RT_MALLOC, RT_FREE, RT_KPRINTF = 0xA0004034, 0xA0004418, 0xA0006878
FOPEN, FREAD, FCLOSE, FGETS = 0xA025D384, 0xA025D6A4, 0xA025CAAC, 0xA025CEA4
READ_IMGINFO, GET_MTD_INFO = 0xA016336C, 0xA01662E8
STUBS = {RT_MALLOC: "rt_malloc", RT_FREE: "rt_free", RT_KPRINTF: "rt_kprintf", FOPEN: "fopen", FREAD: "fread",
         FCLOSE: "fclose", FGETS: "fgets", READ_IMGINFO: "ut_fwimg_read_imginfo", GET_MTD_INFO: "get_mtd_info"}


def roundup(n, p=0x1000):
    return (n + p - 1) & ~(p - 1)


def forge_stock(stock, old=b"- RT -     Thread Operating System", new=b"- RT -     Pwned  Operating System"):
    """return (forged full-flash image, flash offset of the change) - one banner string of the app is renamed"""
    i = stock.find(old)
    assert i > 0 and stock.find(old, i + 1) < 0, "banner not found"
    img = stock[:i] + new + stock[i + len(old):]
    return img, i


class Guest:
    def __init__(self, image, stock):
        self.image, self.stock = image, stock
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        uc = self.uc
        bss_end = struct.unpack_from("<I", image, 0x2DC)[0]
        uc.mem_map(BASE, roundup(bss_end - BASE))
        uc.mem_write(BASE, image)                      # .bss (beyond the file) stays zero, as after rt_hw_board_init
        for a, n in ((SCRATCH, SCRATCH_SIZE), (HEAP, HEAP_SIZE), (FILES, 0x10000), (PERSIST, 0x40000), (STACK_BASE, STACK_TOP - STACK_BASE),
                     (RET, 0x1000)):
            uc.mem_map(a, n)
        self.brk = HEAP
        self.next_obj = SCRATCH
        self.next_keep = PERSIST
        self.files = {}                                # guest path -> bytes (the SD card)
        self.handles = {}                              # FILE* -> [bytes, offset]
        self.next_handle = FILES + 0x100
        self.out = []
        # "current flash": the 0x400-byte 2BL header of the stock image
        self.cur_hdr = self.alloc_obj(stock[:0x400], keep=True)
        uc.mem_write(0xA02A31E0, struct.pack("<I", self.cur_hdr))   # vendor singleton (ut_fwimg_read_imginfo cache)
        # MTD table from sysinfo/mtd (name -> 64 KiB block base), as the boot code builds it
        self.mtd = self._mtd_from_2bl()
        for addr in STUBS:
            uc.hook_add(UC_HOOK_CODE, self._stub, begin=addr, end=addr)
        uc.hook_add(UC_HOOK_CODE, self._trace, begin=MD5_BUF, end=MD5_BUF)
        uc.hook_add(UC_HOOK_CODE, self._trace, begin=CHECK_IMG_SAME, end=CHECK_IMG_SAME)
        uc.hook_add(UC_HOOK_MEM_INVALID, self._invalid)

    def _mtd_from_2bl(self):
        mtd = {}
        for off in range(0x100, 0xF00, 0x40):
            e = self.stock[off:off + 0x40]
            name = e[:0x18].split(b"\0")[0]
            if not name or name.startswith(b"\xff"):
                break
            _z, _z, size, foff, _l, _l2, _f, crc = struct.unpack_from("<8I", e, 0x18)
            if name.startswith(b"ddr"):
                continue
            obj = bytearray(0x80)
            struct.pack_into("<I", obj, 0x24, foff)
            mtd[name] = self.alloc_obj(bytes(obj), keep=True)
        return mtd

    # -- guest memory helpers -----------------------------------------------------
    def alloc_obj(self, data, keep=False):
        """guest buffer holding `data`; keep=True uses the session-wide area that image buffers never reuse"""
        if keep:
            a = self.next_keep
            self.next_keep = roundup(a + len(data), 16)
            assert self.next_keep < PERSIST + 0x40000
        else:
            a = self.next_obj
            self.next_obj = roundup(a + len(data), 16)
            assert self.next_obj < SCRATCH + SCRATCH_SIZE
        self.uc.mem_write(a, data)
        return a

    def cstr(self, addr, maxlen=4096):
        if not addr:
            return None
        data = b""
        while len(data) < maxlen:
            chunk = bytes(self.uc.mem_read(addr + len(data), 64))
            data += chunk
            if b"\0" in chunk:
                break
        return data.split(b"\0", 1)[0]

    def wstr(self, s):
        return self.alloc_obj(s.encode() + b"\0")

    # -- hooks --------------------------------------------------------------------
    def _invalid(self, uc, access, address, size, value, user_data):
        self.out.append("!! invalid memory access type=%d address=0x%08x size=%d pc=0x%08x"
                        % (access, address, size, uc.reg_read(UC_ARM_REG_PC)))
        return False

    def _trace(self, uc, address, size, user_data):
        r = [uc.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
        if address == MD5_BUF:
            self.out.append("    [vendor md5()] data=0x%08x len=%d (0x%x)" % (r[0], r[1], r[1]))
        else:
            self.out.append("    [vendor _ut_fwimg_upgrade_check_img_same()] hdr_a=0x%08x hdr_b=0x%08x flag_out=0x%08x"
                            % (r[0], r[1], r[2]))

    def _stub(self, uc, address, size, user_data):
        name = STUBS[address]
        r0, r1, r2, r3 = (uc.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        sp = uc.reg_read(UC_ARM_REG_SP)
        ret = 0
        if name == "rt_malloc":
            ret = self.brk
            self.brk += roundup(max(r0, 16), 16)
            assert self.brk < HEAP + HEAP_SIZE
            uc.mem_write(ret, b"\0" * roundup(max(r0, 16), 16))
        elif name == "rt_free":
            ret = 0
        elif name == "rt_kprintf":
            regs = [UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
            state = {"i": 0}

            def nxt():
                i = state["i"]
                state["i"] += 1
                if i < 3:
                    return uc.reg_read(regs[i])
                return struct.unpack("<I", bytes(uc.mem_read(sp + 4 * (i - 3), 4)))[0]
            text = self.vfprintf(self.cstr(r0).decode("latin1"), nxt)
            self.out.append("    | " + text.rstrip("\n").replace("\x1b", "\\e"))
            ret = len(text)
        elif name == "fopen":
            path = self.cstr(r0).decode()
            if path in self.files:
                h = self.next_handle
                self.next_handle += 0x10
                self.handles[h] = [self.files[path], 0]
                ret = h
                self.out.append("    [fs] fopen(\"%s\") -> file of %d bytes" % (path, len(self.files[path])))
            else:
                ret = 0
                self.out.append("    [fs] fopen(\"%s\") -> NULL (no such file)" % path)
        elif name == "fread":
            data, off = self.handles[r3]
            n = min(r1 * r2, len(data) - off)
            uc.mem_write(r0, data[off:off + n])
            self.handles[r3][1] = off + n
            ret = n // r1 if r1 else 0
        elif name == "fgets":
            data, off = self.handles[r2]
            j = data.find(b"\n", off, off + r1 - 1)
            line = data[off:(j + 1 if j >= 0 else min(off + r1 - 1, len(data)))]
            uc.mem_write(r0, line + b"\0")
            self.handles[r2][1] = off + len(line)
            ret = r0 if line else 0
        elif name == "fclose":
            self.handles.pop(r0, None)
            ret = 0
        elif name == "ut_fwimg_read_imginfo":
            ret = self.cur_hdr
        elif name == "get_mtd_info":
            nm = self.cstr(r0)
            ret = self.mtd.get(nm, 0)
        uc.reg_write(UC_ARM_REG_R0, ret)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def vfprintf(self, fmt, nxt):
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
            while j < len(fmt) and fmt[j] in "lhz":
                j += 1
            conv, flags = fmt[j], fmt[i + 1:j]
            if conv == "%":
                res.append("%")
            elif conv == "s":
                a = nxt()
                res.append(self.cstr(a).decode("latin1") if a else "(null)")
            elif conv in "diu":
                v = nxt()
                if conv == "d" and v & 0x80000000:
                    res.append(self._num(flags, str(v - (1 << 32))))
                else:
                    res.append(self._num(flags, str(v)))
            elif conv in "xX":
                res.append(self._num(flags, "%x" % nxt()).upper() if conv == "X" else self._num(flags, "%x" % nxt()))
            elif conv == "c":
                res.append(chr(nxt() & 0xFF))
            else:
                res.append(fmt[i:j + 1])
            i = j + 1
        return "".join(res)

    @staticmethod
    def _num(flags, s):
        zero = "0" in flags and not flags.startswith("-")
        width = int(flags.lstrip("-+ #0") or 0)
        pad = "0" if zero else " "
        return s.ljust(width, pad) if flags.startswith("-") else s.rjust(width, pad)

    # -- calls --------------------------------------------------------------------
    def call(self, func, *args, reset_out=True):
        uc = self.uc
        if reset_out:
            self.out = []
        uc.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
        uc.reg_write(UC_ARM_REG_LR, RET)
        for reg, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            uc.reg_write(reg, v)
        try:
            uc.emu_start(func, RET, count=200_000_000)
        except UcError as e:
            self.out.append("!! unicorn error %s at pc=0x%08x" % (e, uc.reg_read(UC_ARM_REG_PC)))
            return None
        r = uc.reg_read(UC_ARM_REG_R0)
        return r - (1 << 32) if r & 0x80000000 else r


def main():
    image = open(sys.argv[1], "rb").read()
    stock = open(sys.argv[2], "rb").read()
    assert image[CHECK_BUFFER - BASE:CHECK_BUFFER - BASE + 8] == bytes.fromhex("0dc0a0e1f0d82de9"), \
        "unexpected instruction at ut_fwimg_upgrade_check_buffer - wrong image?"   # mov ip,sp ; push {r4,r5,fp,ip,lr,pc}
    assert struct.unpack_from("<I", image, IMG_END_WORD)[0] == BASE + len(image)
    forged, at = forge_stock(stock)
    koff, ksize = 0x90000, 0x16CC00                # kernel partition
    kentry = 0x100 + 0x40 * 5                      # entry "kernel" in the 2BL partition table
    assert forged[kentry:kentry + 6] == b"kernel"
    forged = bytearray(forged)
    struct.pack_into("<I", forged, kentry + 0x34, zlib.crc32(forged[koff:koff + ksize]))   # entry crc32, keyless
    forged = bytes(forged)
    md5_stock, md5_forged = hashlib.md5(stock).hexdigest(), hashlib.md5(forged).hexdigest()
    print("stock  image  sha256 %s  md5 %s" % (hashlib.sha256(stock).hexdigest(), md5_stock))
    print("forged image  sha256 %s  md5 %s" % (hashlib.sha256(forged).hexdigest(), md5_forged))
    print("               = stock image with the banner string at flash 0x%X renamed (%d bytes differ) and the"
          " crc32 field of the 'kernel' partition entry set to the new value" % (at, sum(a != b for a, b in zip(stock, forged))))
    g = Guest(image, stock)
    flag = g.alloc_obj(b"\xff" * 4, keep=True)

    def show():
        for line in g.out:
            print(line)

    def rd_flag():
        return struct.unpack("<I", bytes(g.uc.mem_read(flag, 4)))[0]

    def check_layout(tag):
        """ut_fwimg_check_image_file(path, &flag): header comparison against the current flash (no authenticity check)"""
        g.uc.mem_write(flag, b"\xff\xff\xff\xff")
        g.out = []
        r2 = g.call(CHECK_IMAGE_FILE, g.path, flag, reset_out=False)
        show()
        print("=> %s: ut_fwimg_check_image_file() returned %s, *flag=0x%08x (vendor 'upgrade flag' written through the 2nd argument)" % (tag, r2, rd_flag()))

    # ---- 1. network path: ut_fwimg_upgrade_check_buffer() on an uploaded pmg container ----
    print("\n== network path: ut_fwimg_upgrade_check_buffer(buf, &flag) @0xA0164830 - what noodles_cmd_upgrade() runs on an uploaded buffer")
    hdr = bytearray(0x400)
    struct.pack_into("<3I", hdr, 0, PMG_MAGIC, 0x400, len(forged))
    hdr[0x14:0x24] = hashlib.md5(forged).digest()        # the only "protection": a plain MD5 inside the image itself
    pmg = bytes(hdr) + forged                            # [0x400 pmg header][full flash image]
    for label, blob in (("forged pmg container, header digest = MD5(payload) computed by the attacker", pmg),
                        ("same container, one payload byte flipped after the digest was written (stale md5)",
                         pmg[:-1] + bytes([pmg[-1] ^ 1]))):
        buf = g.alloc_obj(blob)
        g.uc.mem_write(flag, b"\xff\xff\xff\xff")
        g.out = []
        r = g.call(CHECK_BUFFER, buf, flag, reset_out=False)
        print("image: %s (%d bytes)" % (label, len(blob)))
        show()
        print("=> returned %s, *flag=0x%08x" % (r, rd_flag()))
        g.next_obj = SCRATCH                            # reuse the scratch buffer for the next image

    # ---- 2. SD-card path: ut_fwimg_verify_image_file("/sd/upgrade/Flash.img", <Flash.md5 text>) ----
    print("\n== SD-card path: ut_fwimg_verify_image_file(\"/sd/upgrade/Flash.img\", <Flash.md5 text>) @0xA0164FB0"
          " - what apl_sd_upgrade() runs (0xA010A8DC)")
    g.brk, g.next_obj = HEAP, SCRATCH
    g.path = g.wstr("/sd/upgrade/Flash.img")
    sd = "/sd/upgrade/Flash.img"

    def run(tag, content, md5_text, layout):
        g.files[sd] = content
        g.out = []
        r = g.call(VERIFY_IMAGE_FILE, g.path, g.wstr(md5_text))
        show()
        print("=> %s: ut_fwimg_verify_image_file() returned %s" % (tag, r))
        if layout:
            check_layout(tag)
        return r

    print("SD card: /sd/upgrade/Flash.img = %s, /sd/upgrade/Flash.md5 = %s" % (
        "forged full-flash image (%d bytes)" % len(forged), "attacker's text"))
    r_ok = run("forged image + Flash.md5 = MD5(forged)", forged, md5_forged, True)
    r_none = run("forged image, NO Flash.md5 on the card (empty text)", forged, "", True)
    r_bad = run("forged image + Flash.md5 left as the vendor's (stock) digest", forged, md5_stock, False)
    r_stock = run("control: STOCK image + its own digest", stock, md5_stock, True)
    r_garbage = run("control: random 0x1000 bytes + its own digest", bytes(range(256)) * 16,
                    hashlib.md5(bytes(range(256)) * 16).hexdigest(), True)
    print("\nsummary (ut_fwimg_verify_image_file return values): forged+own md5=%s, forged+no md5 file=%s, "
          "forged+stock md5=%s, stock=%s, garbage=%s   [negative = rejected]" % (r_ok, r_none, r_bad, r_stock, r_garbage))


if __name__ == "__main__":
    main()
