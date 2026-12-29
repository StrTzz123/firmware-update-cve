#!/usr/bin/env python3
"""B09-28: who calls RSA_public_decrypt / PEM_read_PUBKEY in the Eltex application binaries, and
what are those functions about?  (pyelftools + capstone; run with the iotverify python)

usage: xref_pubkey.py <elf> [<elf> ...]

For every function that calls one of the primitives the script lists the C strings the function
references (adrp+add pairs), so the purpose (license check vs. firmware check) is visible.
"""
import sys
from collections import defaultdict
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from elftools.elf.elffile import ELFFile

md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)

WANT = {"RSA_public_decrypt", "PEM_read_PUBKEY", "MD5", "MD5Init"}


def words(buf, addr):
    """decode every 4-byte word separately: md.disasm() on a whole .text stops at the first word it
    cannot decode (bti/pac hints, literal pools) and silently hides every later call site"""
    out = []
    for o in range(0, len(buf) - 3, 4):
        for i in md.disasm(buf[o:o + 4], addr + o):
            out.append(i)
    return out


def cstr(data, off):
    e = data.find(b"\0", off)
    return data[off:e].decode("latin-1")


def analyse(path):
    print("=" * 100)
    print(path)
    f = open(path, "rb")
    data = f.read()
    f.seek(0)
    elf = ELFFile(f)
    def va2off(va):
        for s in elf.iter_sections():
            if s["sh_addr"] <= va < s["sh_addr"] + s["sh_size"] and s["sh_type"] != "SHT_NOBITS":
                return s["sh_offset"] + va - s["sh_addr"]
        return None
    # GOT slot -> symbol name (PLT relocations)
    got = {}
    for sec in elf.iter_sections():
        if sec.header["sh_type"] in ("SHT_RELA", "SHT_REL"):
            symtab = elf.get_section(sec.header["sh_link"])
            for r in sec.iter_relocations():
                if True:
                    nm = symtab.get_symbol(r["r_info_sym"]).name
                    if nm in WANT:
                        got[r["r_offset"]] = nm
    # PLT stubs: adrp x16,page ; ldr x17,[x16,#off] ; add x16,x16,#off ; br x17
    plt = {}
    for sec in elf.iter_sections():
        if sec.name in (".plt", ".iplt", ".plt.sec") or "plt" in sec.name:
            ins = words(sec.data(), sec["sh_addr"])
            page = None
            for i in ins:
                if i.mnemonic == "adrp":
                    page = int(i.op_str.split(", ")[1].lstrip("#"), 16)
                elif i.mnemonic == "ldr" and page is not None and "x17" in i.op_str:
                    off = int(i.op_str.split("#")[-1].rstrip("]"), 16)
                    addr = page + off
                    if addr in got:
                        plt[i.address - 4] = got[addr]   # adrp x16 is the word before ldr x17
    text = elf.get_section_by_name(".text")
    ins = words(text.data(), text["sh_addr"])
    # function starts = previous `stp x29, x30, [sp, #-N]!` preceded by `sub sp, sp, #N`
    starts = set()
    prev = None
    for i in ins:
        if i.mnemonic == "sub" and i.op_str.startswith("sp, sp,"):
            prev = i.address
        elif i.mnemonic == "stp" and i.op_str.startswith("x29, x30, [sp, #-") and prev is not None:
            starts.add(prev)
            prev = None
        elif i.mnemonic not in ("paciasp", "stp", "sub"):
            prev = None
    # calls
    callers = defaultdict(set)
    cur = None
    for i in ins:
        if i.address in starts:
            cur = i.address
        if i.mnemonic == "bl" and cur is not None:
            try:
                tgt = int(i.op_str.lstrip("#"), 16)
            except ValueError:
                continue
            if tgt in plt:
                callers[cur].add((i.address, plt[tgt]))
    # strings per function: adrp+add -> cstring
    def strings_of(lo, hi):
        out, page = [], None
        for i in ins:
            if i.address < lo or i.address >= hi:
                continue
            if i.mnemonic == "adrp":
                page = int(i.op_str.split(", ")[1].lstrip("#"), 16)
            elif i.mnemonic == "add" and page is not None and "#" in i.op_str:
                try:
                    off = int(i.op_str.split("#")[-1], 16)
                except ValueError:
                    continue
                o = va2off(page + off)
                if o and 0 < o < len(data) and 32 <= data[o] < 127:
                    s = cstr(data, o)
                    if 3 <= len(s) < 140:
                        out.append(s)
        return out
    order = sorted(starts)
    for fn in sorted(callers):
        hi = min([s for s in order if s > fn] + [text["sh_addr"] + text["sh_size"]])
        strs = strings_of(fn, hi)
        print("function 0x%x-0x%x calls: %s" % (fn, hi, sorted({n for _, n in callers[fn]})))
        for a, n in sorted(callers[fn]):
            print("    0x%x  bl %s" % (a, n))
        for s in strs[:40]:
            print("        str: %r" % s)
        if len(strs) > 40:
            print("        ... %d more" % (len(strs) - 40))


for p in sys.argv[1:]:
    analyse(p)
