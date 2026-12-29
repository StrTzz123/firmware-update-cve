#!/usr/bin/env python3
"""xref_update.py <update-elf>   (needs capstone)

Decodes the complete .text of the vendor updater and lists every call site of the
verification-related functions, to show what the update path really checks:
  UPFW_verify  - the only integrity check before flashing (plain CRC32)
  md5/MD5*     - present in the binary but never called (dead code)
"""
import struct
import sys

import capstone


def main():
    path = sys.argv[1]
    d = open(path, "rb").read()
    shoff = struct.unpack_from("<Q", d, 0x28)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", d, 0x3A)
    secs, strtaboff = [], 0
    for i in range(shnum):
        s = d[shoff + i * shentsize: shoff + (i + 1) * shentsize]
        f = struct.unpack("<IIQQQQIIQQ", s)
        secs.append(f)
        if i == shstrndx:
            strtaboff = f[4]

    def nm(n):
        return d[strtaboff + n:d.index(b"\0", strtaboff + n)].decode()

    syms = {}
    try:
        import subprocess
        for line in subprocess.run(["readelf", "-sW", "--dyn-syms", path], capture_output=True,
                                   text=True).stdout.splitlines():
            f = line.split()
            if len(f) >= 8 and f[3] == "FUNC" and f[1] != "0":
                syms[int(f[1], 16)] = f[7].split("@")[0]
    except OSError:
        pass
    text = next(s for s in secs if nm(s[0]) == ".text")
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    targets = {0x406B18: "UPFW_verify", 0x4035E0: "md5", 0x403294: "MD5Init", 0x403338: "MD5Update",
               0x4034EC: "MD5Final", 0x40BF18: "crc32", 0x405D2C: "cmp_u32@0x405d2c",
               0x407900: "UPFW_run_update", 0x4076AC: "UPFW_version_check",
               0x407338: "UPFW_analysis_img", 0x40A314: "nand_flash_write_file",
               0x40A664: "nand_flash_write_fs_file"}
    xrefs, n = {}, 0
    for ins in md.disasm(d[text[4]:text[4] + text[5]], text[3]):
        n += 1
        if ins.mnemonic in ("bl", "b") and ins.op_str.startswith("#"):
            t = int(ins.op_str[1:], 16)
            for a, name in targets.items():
                if t == a:
                    xrefs.setdefault(name, []).append("%s@0x%x" % (ins.mnemonic, ins.address))
    print("%s: .text 0x%x..0x%x, %d instructions decoded (%d expected), %d dynamic functions" % (
        path, text[3], text[3] + text[5], n, text[5] // 4, len(syms)))
    for a, name in targets.items():
        print("%-24s calls: %s" % (name, " ".join(xrefs.get(name, [])) or "NONE (dead code)"))


if __name__ == "__main__":
    main()
