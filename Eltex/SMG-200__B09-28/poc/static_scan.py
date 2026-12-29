#!/usr/bin/env python3
"""B09-28 static cross-check: does any ELF in the firmware import or embed a signature-verification
primitive?  (ELF64/32 little/big endian dynsym parsed with struct; no external tools.)

usage: static_scan.py <dir> [<dir> ...]
Prints every ELF whose dynamic undefined symbols or rodata strings match the pattern, and a summary.
"""
import re, struct, sys, os
from pathlib import Path

PAT = re.compile(rb"(RSA_verify|RSA_public_decrypt|EVP_Verify|EVP_DigestVerify|X509_verify|PEM_read(_bio)?_(RSA|EVP_PKEY|X509|EC)?[A-Za-z_]*Pub|PEM_read_PUBKEY|DSA_verify|ECDSA_verify)")
IMPORT = re.compile(rb"^(RSA_verify|RSA_public_decrypt|EVP_Verify\w*|EVP_DigestVerify\w*|X509_verify\w*|PEM_read(_bio)?_\w*Pub\w*|PEM_read_PUBKEY|DSA_verify|ECDSA_verify)$")


def dynsyms(data):
    """yield (name, defined) for the .dynsym table"""
    if data[:4] != b"\x7fELF":
        return
    ei_class, ei_data = data[4], data[5]
    end = "<" if ei_data == 1 else ">"
    if ei_class == 2:
        e_shoff, = struct.unpack_from(end + "Q", data, 0x28)
        e_shentsize, e_shnum, e_shstrndx = struct.unpack_from(end + "HHH", data, 0x3A)
        secs = [struct.unpack_from(end + "IIQQQQIIQQ", data, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    else:
        e_shoff, = struct.unpack_from(end + "I", data, 0x20)
        e_shentsize, e_shnum, e_shstrndx = struct.unpack_from(end + "HHH", data, 0x2E)
        secs = [struct.unpack_from(end + "IIIIIIIIII", data, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    dyn = sym = None
    for s in secs:
        if s[1] == 6:  # SHT_DYNAMIC
            dyn = s
        if s[1] == 11:  # SHT_DYNSYM
            sym = s
    if not dyn or not sym:
        return
    # DT_STRTAB (tag 5) in .dynamic gives the vaddr of the string table; map it to a SHT_STRTAB section
    strtab = None
    for o in range(dyn[4], dyn[4] + dyn[5], 16 if ei_class == 2 else 8):
        tag, val = struct.unpack_from(end + ("qQ" if ei_class == 2 else "iI"), data, o)
        if tag == 5:
            for s in secs:
                if s[1] == 3 and s[3] <= val < s[3] + s[5]:
                    strtab = s
            break
    if strtab is None:
        return
    str_off = strtab[4]
    n = sym[5] // sym[9]
    for i in range(n):
        off = sym[4] + i * sym[9]
        if ei_class == 2:
            st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from(end + "IBBHQQ", data, off)
        else:
            st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from(end + "IIIBBH", data, off)
        e = data.index(b"\0", str_off + st_name)
        yield data[str_off + st_name:e], st_shndx != 0


total = hits = 0
for d in sys.argv[1:]:
    for root, _, files in os.walk(d):
        for f in sorted(files):
            p = Path(root) / f
            if p.is_symlink():
                continue
            try:
                data = p.read_bytes()
            except OSError:
                continue
            if data[:4] != b"\x7fELF":
                continue
            total += 1
            imports = sorted({n.decode() for n, defined in dynsyms(data) if not defined and IMPORT.match(n)})
            names = sorted({m.group(1) for m in PAT.finditer(data)})
            if imports or names:
                hits += 1
                print("%-70s size=%-8d imports=%s strings=%s" % (str(p)[-70:], len(data), imports, names))
print("ELF files scanned: %d, with any match: %d" % (total, hits))
