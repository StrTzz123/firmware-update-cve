#!/usr/bin/env python3
"""Dump the NAND partition table from the vendor device tree (B08-13, fdt image)
and print it as the /proc/mtd text the flasher expects.

  fdt_mtd_table.py <fdt.img> [--mtd]
"""
import struct
import sys

FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9


def parse(blob):
    magic, totalsize, off_struct, off_strings, _rsv, _ver, _cv = struct.unpack_from(">7I", blob, 0)
    assert magic == 0xD00DFEED, hex(magic)
    pos = off_struct
    stack, out = [], []
    while True:
        tok, = struct.unpack_from(">I", blob, pos)
        pos += 4
        if tok == FDT_BEGIN_NODE:
            end = blob.index(b"\0", pos)
            stack.append(blob[pos:end].decode())
            pos = (end + 4) & ~3
        elif tok == FDT_END_NODE:
            n = stack.pop()
            if n == "/" or n == "":
                break
        elif tok == FDT_PROP:
            ln, nameoff = struct.unpack_from(">II", blob, pos)
            pos += 8
            val = blob[pos:pos + ln]
            pos = (pos + ln + 3) & ~3
            end = blob.index(b"\0", off_strings + nameoff)
            name = blob[off_strings + nameoff:end].decode()
            out.append(("/".join(stack), name, val))
        elif tok == FDT_NOP:
            continue
        elif tok == FDT_END:
            break
    return out


def main():
    blob = open(sys.argv[1], "rb").read()
    props = parse(blob)
    want_mtd = "--mtd" in sys.argv
    # Novatek style: <controller>/partition_<name> { label = "<name>"; reg = <0 off size>; }
    node = None
    for p, n, v in props:
        if n == "label" and "/partition_" in p:
            node = p.rsplit("/", 1)[0]
            break
    if node is None:
        print("no partition_* nodes with labels found")
        return 1
    rows = []
    for p, n, v in props:
        if p.startswith(node + "/partition_") and n == "label":
            name = v.split(b"\0")[0].decode()
            reg = [v2 for p2, n2, v2 in props if p2 == p and n2 == "reg"]
            if reg and len(reg[0]) == 16:
                _hi, off, _hi2, size = struct.unpack(">4I", reg[0])
                rows.append((off, size, name))
    rows.sort(key=lambda r: r[0])          # stable: 'all' (offset 0) stays after 'loader'
    if want_mtd:
        for i, (off, size, name) in enumerate(rows):
            print('mtd%d: %08x 00020000 "%s"' % (i, size, name))
        return 0
    for i, (off, size, name) in enumerate(rows):
        if want_mtd:
            print('mtd%d: %08x 00020000 "%s"' % (i, size, name))
        else:
            print("mtd%-2d %-12s offset=0x%08x size=0x%08x" % (i, name, off, size))
    for p, n, v in props:
        if n in ("erase-size", "noerase-size", "#address-cells", "#size-cells") and p.startswith(node):
            print("# %s %s = %s" % (p, n, v.hex()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
