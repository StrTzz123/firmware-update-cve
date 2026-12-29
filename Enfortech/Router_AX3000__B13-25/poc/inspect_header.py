#!/usr/bin/env python3
"""Read-only inspection of the Enfortech Router AX3000 (luofu) update package header.
Usage: inspect_header.py <firmware.bin>"""
import hashlib, struct, sys, zlib

HDR = 0x5B8
SEC = 0x4C
SEC_NAME = {0x20001: "esbc", 0x20002: "kernel", 0x20003: "rootfs"}


def header_crc(data):
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0xEDB88320 if crc & 1 else 0)
    return crc & 0xFFFFFFFF


def main():
    p = sys.argv[1]
    d = open(p, "rb").read()
    h = d[:HDR]
    pkg = struct.unpack(">I", h[0x5B0:0x5B4])[0]
    hcrc = struct.unpack(">I", h[0x5B4:0x5B8])[0]
    print("sha256                     : " + hashlib.sha256(d).hexdigest())
    print("file size                  : %#x (%d bytes)" % (len(d), len(d)))
    print("magic                      : %s  (%r)" % (h[:10].hex(" "), h[:10]))
    print("board  @hdr+0x94           : %s" % h[0x94:0xA4].rstrip(b"\0").decode())
    print("chip   @hdr+0xA4           : %s" % h[0xA4:0xB4].rstrip(b"\0").decode())
    print("signature flag hdr[0xE4]   : %#04x  -> %s" % (h[0xE4], "RSA signature check is SKIPPED" if h[0xE4] == 0 else "RSA signature check enabled"))
    n = struct.unpack(">I", h[0xEC:0xF0])[0]
    print("section count @hdr+0xEC    : %d" % n)
    for i in range(n):
        t, off, ln = struct.unpack(">III", h[0xF0 + i * SEC:0xF0 + i * SEC + 12])
        print("  [%d] type=%#x (%-6s) offset=%#x length=%#x (%d bytes)" % (i, t, SEC_NAME.get(t, "?"), off, ln, ln))
    print("package length @hdr+0x5B0  : %#x" % pkg)
    print("header CRC field @hdr+0x5B4: %#010x   recomputed: %#010x   %s" % (hcrc, header_crc(h[:0x5B4]), "MATCH" if header_crc(h[:0x5B4]) == hcrc else "MISMATCH"))
    slot = d[pkg - 0x180:pkg - 4]
    print("signature slot (last 0x180 bytes minus trailing CRC): %d bytes, all 0xFF: %s -> %s" % (len(slot), set(slot) == {0xFF}, "no RSA signature present" if set(slot) == {0xFF} else "signature bytes present"))
    tail = struct.unpack("<I", d[pkg - 4:pkg])[0]
    calc = zlib.crc32(d[:pkg - 4]) & 0xFFFFFFFF
    print("trailing CRC32 field       : %#010x   recomputed over [0, len-4): %#010x   %s  (standard unkeyed CRC-32)" % (tail, calc, "MATCH" if tail == calc else "MISMATCH"))
    pad = d[pkg:]
    print("bytes after package end    : %d bytes, values seen: %s" % (len(pad), sorted(set(pad))[:4]))


if __name__ == "__main__":
    main()
