#!/usr/bin/env python3
"""Annotated ARM disassembly of a range in the bare U-Boot image (capstone, iotverify env).

pc-relative loads are annotated with the literal they fetch and, when it is a string, its text;
bl/b targets are resolved.  Addresses are virtual addresses of the LOAD segment.

Usage: disasm_uboot.py <openwrt-ipq807x-u-boot.mbn> <start_vaddr_hex> <end_vaddr_hex>
"""
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN


# library routines identified from the code of the functions themselves (see report)
NAMES = {
    0x4A923038: "fdt_check_header", 0x4A924938: "fit_check_format", 0x4A923E88: "fit_image_get_node",
    0x4A924624: "fit_image_check_hashes", 0x4A924018: "fit_image_get_data", 0x4A920CC8: "getenv",
    0x4A959310: "simple_strtoul", 0x4A95823C: "memmem", 0x4A959110: "printf", 0x4A921374: "puts",
    0x4A9259E4: "run_command", 0x4A9590B0: "snprintf", 0x4A920ABC: "setenv", 0x4A95D520: "cambium_simage_check",
    0x4A95D750: "run_script_subimage", 0x4A95D7B8: "uip_poll", 0x4A958304: "mdelay", 0x4A9214D8: "ctrlc",
}


def load(path):
    blob = open(path, "rb").read()
    phoff, _shoff, _flags, _ehsize, phentsize, phnum = struct.unpack_from("<3I3H", blob, 28)
    for i in range(phnum):
        p_type, p_off, p_vaddr, _pa, p_filesz, _memsz = struct.unpack_from("<6I", blob, phoff + i * phentsize)
        if p_type == 1:
            return blob[p_off:p_off + p_filesz], p_vaddr
    raise SystemExit("no PT_LOAD segment")


def main():
    blob, vaddr = load(sys.argv[1])
    start, end = int(sys.argv[2], 16), int(sys.argv[3], 16)

    def cstr(a, maxlen=70):
        if not (vaddr <= a < vaddr + len(blob)):
            return None
        o = a - vaddr
        e = blob.find(b"\0", o, o + maxlen + 1)
        if e < 0 or e == o:
            return None
        s = blob[o:e]
        return s.decode("latin1").replace("\n", "\\n") if all(32 <= c < 127 for c in s) else None

    cs = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
    cs.skipdata = True
    for ins in cs.disasm(blob[start - vaddr:end - vaddr], start):
        txt = "%08x:  %-7s %s" % (ins.address, ins.mnemonic, ins.op_str)
        if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
            try:
                imm = int(ins.op_str.split("#")[1].rstrip("]"), 0)
            except Exception:
                imm = 0
            tgt = ((ins.address + 8) & ~3) + imm
            val = struct.unpack_from("<I", blob, tgt - vaddr)[0]
            s = cstr(val)
            txt += "    ; = 0x%08x%s" % (val, '  "%s"' % s if s else "")
        elif ins.mnemonic in ("bl", "b") or ins.mnemonic.startswith("b") and ins.op_str.startswith("#"):
            try:
                t = int(ins.op_str.lstrip("#"), 0)
                if abs(t - ins.address) < 0x100000:
                    txt += "    ; -> %08x %s" % (t, NAMES.get(t, ""))
            except Exception:
                pass
        print(txt)


if __name__ == "__main__":
    main()
