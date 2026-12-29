#!/usr/bin/env python3
"""Build the entry-patch harness for B16-27 (TRENDnet TEG-524WS, ISS.exe v2.10.024).

  patch_iss.py <orig_ISS.exe> <out_ISS.exe> <workdir>

1. cross-compiles driver.c (clang -> ld.lld, MIPS32 BE o32, no libc) and links it
   at 0x7a7220 = the ELF entry of ISS.exe (_start, followed by json-c code that
   the update gate never calls),
2. writes the driver image into a SCRATCH COPY of ISS.exe, points e_entry at it,
3. repoints the GOT slots of the vendor functions that need a live OS or the
   flash (task delay, status, syslog, trace, SNMP trap, NVRAM, flash writer) to
   recording stubs.  The gate itself - CmFirmwareWriteFile,
   CmFirmwareVerifyChecksum, CmFirmwareCheckHeader - is left byte-identical.
Every changed byte range is listed in <workdir>/patch_report.txt.
"""
import os
import subprocess
import sys

from elftools.elf.elffile import ELFFile

DRIVER_BASE = 0x7A7220
DRIVER_LIMIT = 0x7B0000          # stays inside json-c (array_list/lh_table/printbuf/json_object)
LOAD_BIAS = 0x400000             # vaddr - file offset of the R+X segment

FN_WRITEFILE = 0x19C611C
FN_VERIFY = 0x19C4B20
FN_CHECKHDR = 0x19C3254
FN_MODELNAME = 0xF891FC

# (caller function, GOT offset, vendor symbol expected in the slot, stub)
HOOKS = [
    (FN_WRITEFILE, -0x2998, "OsixTskDelay", "hook_OsixTskDelay"),
    (FN_WRITEFILE, 0x664, "CmSetFwStatus", "hook_CmSetFwStatus"),
    (FN_WRITEFILE, 0x17B4, "CmSysLogMsg", "hook_CmSysLogMsg"),
    (FN_WRITEFILE, -0x2D14, "CmFirmwareWriteDataToFlash", "hook_CmFirmwareWriteDataToFlash"),
    (FN_VERIFY, 0x46D4, "CmAPISetFwSizeWithLock", "hook_CmAPISetFwSizeWithLock"),
    (FN_VERIFY, -0x2EE4, "UtlTrcLog", "hook_UtlTrcLog"),
    (FN_VERIFY, -0x3F80, "CmCdpApiTrapMsgNotify", "hook_CmCdpApiTrapMsgNotify"),
    (FN_VERIFY, 0x2534, "CmFirmwareUpgradeSnmpTrap", "hook_CmFirmwareUpgradeSnmpTrap"),
    (FN_VERIFY, -0x768, "CmAPIMockFun", "hook_CmAPIMockFun"),
    (FN_CHECKHDR, 0x2BE4, "nvram_get_board_version", "hook_nvram_get_board_version"),
]
# data slots whose values are vendor global addresses used by the stand-ins
DATA_SLOTS = [
    (FN_MODELNAME, -0x73CC, "A_SERIESID"),
    (FN_MODELNAME, 0x207C, "A_BOARDPROFILE_PP"),
    (FN_MODELNAME, 0x46EC, "A_CONFIGID"),
    (FN_VERIFY, 0x49A4, "A_FWOPERATEINFO_PP"),
    (FN_VERIFY, 0x4A90, "A_FWUPGRADEIMAGEID"),
]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(" ".join(cmd) + "\n" + r.stdout + r.stderr + "\n")
        sys.exit(1)
    return r.stdout


def main():
    orig, out, work = sys.argv[1:4]
    here = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(work, exist_ok=True)
    elf = ELFFile(open(orig, "rb"))
    segs = [(s["p_vaddr"], s["p_filesz"], s["p_offset"]) for s in elf.iter_segments()
            if s["p_type"] == "PT_LOAD"]
    raw = open(orig, "rb").read()

    def pread(va, n):
        for v, sz, off in segs:
            if v <= va < v + sz:
                return raw[off + va - v:off + va - v + n]
        raise SystemExit("va %#x not file-backed" % va)

    def va2off(va):
        for v, sz, off in segs:
            if v <= va < v + sz:
                return off + va - v
        raise SystemExit("va %#x not file-backed" % va)

    def gp_of(fn):
        hi = int.from_bytes(pread(fn, 4), "big")
        lo = int.from_bytes(pread(fn + 4, 4), "big")
        assert hi >> 26 == 0x0F and (lo >> 26) == 0x09 and ((hi >> 16) & 31) == 28 \
            and ((lo >> 21) & 31) == 28 and ((lo >> 16) & 31) == 28, "no gp prologue at %#x" % fn
        lo = lo & 0xFFFF
        if lo >= 0x8000:
            lo -= 0x10000
        return ((hi << 16) + lo + fn) & 0xFFFFFFFF

    syms = {s.name: s["st_value"] for s in elf.get_section_by_name(".dynsym").iter_symbols()
            if s.name and s["st_value"]}
    relocs = set(r["r_offset"] for r in elf.get_section_by_name(".rel.dyn").iter_relocations())

    report = ["patch report for %s" % out]
    defs = []
    for fn, off, macro in DATA_SLOTS:
        slot = (gp_of(fn) + off) & 0xFFFFFFFF
        val = int.from_bytes(pread(slot, 4), "big")
        assert slot not in relocs and val, "slot %#x reloc/zero" % slot
        defs.append("-D%s=%#x" % (macro, val))
        report.append("data slot %#x (gp(%#x)%+#x) -> %s = %#x" % (slot, fn, off, macro, val))

    drv_elf = os.path.join(work, "driver.elf")
    run(["clang", "--target=mips-linux-gnu", "-march=mips32", "-mabi=32", "-mbig-endian",
         "-mno-abicalls", "-fno-pic", "-G0", "-Os", "-fno-builtin", "-fno-stack-protector",
         "-nostdlib", "-fuse-ld=lld", "-no-pie", "-Wl,-N", "-Wl,--build-id=none",
         "-Wl,-e,_start",
         "-Wl,-Ttext=%#x" % DRIVER_BASE] + defs +
        ["-o", drv_elf, os.path.join(here, "driver.c")])
    de = ELFFile(open(drv_elf, "rb"))
    loads = [s for s in de.iter_segments() if s["p_type"] == "PT_LOAD"]
    assert len(loads) == 1, "driver must be one PT_LOAD"
    ls = loads[0]
    assert ls["p_vaddr"] == DRIVER_BASE, "driver linked at %#x" % ls["p_vaddr"]
    assert de.get_section_by_name(".bss")["sh_size"] == 0, "driver has .bss (not file-backed)"
    assert ls["p_memsz"] - ls["p_filesz"] <= 0x20, "driver has zero-fill beyond padding"
    entry = de.header["e_entry"]
    assert DRIVER_BASE <= entry < DRIVER_BASE + ls["p_filesz"], "entry outside driver"
    assert DRIVER_BASE + ls["p_filesz"] <= DRIVER_LIMIT, "driver too large: %#x" % ls["p_filesz"]
    draw = open(drv_elf, "rb").read()
    driver = draw[ls["p_offset"]:ls["p_offset"] + ls["p_filesz"]]
    dsyms = {s.name: s["st_value"] for s in de.get_section_by_name(".symtab").iter_symbols()
             if s.name}

    buf = bytearray(raw)
    doff = DRIVER_BASE - LOAD_BIAS
    buf[doff:doff + len(driver)] = driver
    report.append("driver image: %d bytes at vaddr %#x (file offset %#x); covers vendor [%#x..%#x]"
                  % (len(driver), DRIVER_BASE, doff, DRIVER_BASE, DRIVER_BASE + len(driver)))
    buf[0x18:0x1C] = entry.to_bytes(4, "big")
    report.append("e_entry %#x -> %#x (driver _start)" % (int.from_bytes(raw[0x18:0x1C], "big"), entry))

    for fn, off, vendor, stub in HOOKS:
        slot = (gp_of(fn) + off) & 0xFFFFFFFF
        cur = int.from_bytes(pread(slot, 4), "big")
        assert slot not in relocs, "slot %#x has a loader relocation" % slot
        assert cur == syms[vendor], "slot %#x holds %#x, expected %s %#x" % (
            slot, cur, vendor, syms[vendor])
        so = va2off(slot)
        buf[so:so + 4] = dsyms[stub].to_bytes(4, "big")
        report.append("GOT hook %#x (caller %#x gp%+#x): %s %#x -> %s %#x"
                      % (slot, fn, off, vendor, cur, stub, dsyms[stub]))

    if out != orig:
        open(out, "wb").write(buf)
    # verify the gate functions are byte-identical
    new = open(out, "rb").read()
    for name in ("CmFirmwareWriteFile", "CmFirmwareVerifyChecksum", "CmFirmwareCheckHeader",
                 "CmFWImgDecryptHandler"):
        a = syms[name]
        o = a - LOAD_BIAS
        assert new[o:o + 0x200] == raw[o:o + 0x200], "%s modified!" % name
        report.append("unchanged: %s @%#x (first 0x200 bytes identical)" % (name, a))
    changed = sum(1 for i in range(0, len(raw), 4) if raw[i:i + 4] != new[i:i + 4]) * 4
    report.append("total changed 4-byte words (driver area + ELF header + GOT): %d bytes" % changed)
    with open(os.path.join(work, "patch_report.txt"), "w") as f:
        f.write("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
