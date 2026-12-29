#!/usr/bin/env python3
"""Parse the TLV chain of a MikroTik NPK file (read-only).

usage: npk_tlv.py <firmware.npk> [out_dir]

Layout: 0x00 u32 magic 0xBAD0F11E | 0x04 u32 (file size - 8).  From offset 8 the file
is a chain of {u16 type; u32 size; payload[size]} records.  This is exactly how the
RouterOS installer stream parser reads the file (installer 0x167f4, 0x18c94):
  type 0x19 (size 0)  hash-algorithm marker (selects SHA-256, installer 0x16924)
  type 0x01           package name block (32 bytes: name, version, build time)
  type 0x18/0x10/0x02/0x17/0x03/0x16   channel, architecture, description, digest, ...
  type 0x15           squashfs root file system
  type 0x04           boot image (zlib)
  type 0x09           signature block
If out_dir is given the type-0x15 payload is written to <out_dir>/root.squashfs.
"""
import hashlib, os, struct, sys

NAMES = {0x19: "hash marker", 0x01: "name block", 0x18: "channel", 0x10: "architecture",
         0x02: "description", 0x17: "digest string", 0x03: "flags", 0x16: "padding",
         0x15: "squashfs", 0x07: "flag byte", 0x04: "boot image", 0x09: "signature",
         0x12: "channel"}


def parse(path):
    data = open(path, "rb").read()
    magic, total = struct.unpack_from("<II", data, 0)
    if magic != 0xBAD0F11E or total + 8 != len(data):
        raise SystemExit("not an NPK file or length field mismatch")
    tlvs, off = [], 8
    while off + 6 <= len(data):
        t, size = struct.unpack_from("<HI", data, off)
        tlvs.append((off, t, data[off + 6: off + 6 + size]))
        off += 6 + size
    if off != len(data):
        raise SystemExit("TLV chain ends at 0x%X, file size 0x%X" % (off, len(data)))
    return data, tlvs


def main():
    fw = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else None
    data, tlvs = parse(fw)
    print("file    : %s" % fw)
    print("size    : %d bytes (0x%X)" % (len(data), len(data)))
    print("sha256  : %s" % hashlib.sha256(data).hexdigest())
    print("magic   : 0x%08x, len-8 field 0x%08x (matches file size: yes)" % (0xBAD0F11E, len(data) - 8))
    print("TLV chain from offset 0x08:")
    for off, t, payload in tlvs:
        desc = ""
        if len(payload) <= 48 and t not in (0x15, 0x04):
            desc = "  %r" % payload
        print("  @0x%06X  type=0x%02X  size=0x%X  %s%s" % (off, t, len(payload), NAMES.get(t, "?"), desc))
        if t == 0x15 and out:
            p = os.path.join(out, "root.squashfs")
            open(p, "wb").write(payload)
            print("            -> %s (%d bytes, sha256 %s)"
                  % (p, len(payload), hashlib.sha256(payload).hexdigest()))
        if t == 0x09:
            for i in range(0, len(payload), 32):
                print("            sig+%02X: %s" % (i, payload[i:i + 32].hex()))
    print("chain ends exactly at file size: yes (%d TLVs)" % len(tlvs))


if __name__ == "__main__":
    main()
