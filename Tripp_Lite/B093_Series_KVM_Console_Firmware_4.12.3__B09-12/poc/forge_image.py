#!/usr/bin/env python3
"""Forge a Tripp Lite B093 (4.12.3) firmware image that passes the vendor `netflash` checks.

The update chain has no signature verification.  The only integrity value in an
image is a 16-bit additive checksum stored big-endian in the last two bytes
(`/bin/netflash`, check_checksum at vaddr 0x13798):

    csum = fold16(sum(image[0 : len-2]))        # the two 0x00 bytes before it add nothing
    expected = big-endian uint32 of image[-4:]   # 0x0000_XXXX

followed by a plaintext trailer  <version>\0<vendor>\0<product>\0\0 .

Usage:
  forge_image.py ORIG.flash OUT.flash [--set OFF=HEXBYTES]... [--version V]
                 [--vendor V] [--product V] [--no-fix]

  --set OFF=HEX     write HEXBYTES at flash offset OFF (accepts 0x...)
  --version/--vendor/--product   replace the trailer string (must keep its length)
  --no-fix          do NOT repair the checksum (creates a "bad checksum" control image)
"""
import argparse
import struct
import sys


def fold16(value):
    value = (value & 0xFFFF) + (value >> 16)
    return (value >> 16) + (value & 0xFFFF)


def netflash_checksum(image):
    """Same result as netflash's running sum minus the 4-byte trailer."""
    return fold16(sum(image[:-4]))


def parse_trailer(image):
    """Split <version>\0<vendor>\0<product>\0\0<CS16> into (version, vendor, product)."""
    p = len(image) - 4  # the NUL that terminates <product>; then one more NUL, then CS16
    out = []
    for _ in range(3):
        if image[p] != 0:
            raise SystemExit("trailer not found: not a plain netflash image")
        s = image.rfind(b"\0", 0, p) + 1
        out.append((s, bytes(image[s:p])))
        p = s - 1
    version, vendor, product = out[2][1], out[1][1], out[0][1]
    return version, vendor, product


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--set", action="append", default=[], metavar="OFF=HEX")
    ap.add_argument("--version")
    ap.add_argument("--vendor")
    ap.add_argument("--product")
    ap.add_argument("--no-fix", action="store_true")
    a = ap.parse_args()

    image = bytearray(open(a.src, "rb").read())
    version, vendor, product = parse_trailer(image)
    tver = len(image) - 4 - len(product) - 1 - len(vendor) - 1 - len(version)
    tvendor, tprod = tver + len(version) + 1, tver + len(version) + 1 + len(vendor) + 1
    print("trailer: version=%r vendor=%r product=%r at 0x%x, checksum bytes %s"
          % (version, vendor, product, tver, bytes(image[-2:]).hex()))
    print("checksum of input: 0x%04x" % netflash_checksum(image))

    def replace(start, old, new):
        if len(new) != len(old):
            raise SystemExit("replacement must keep the length of %r" % old)
        image[start:start + len(old)] = new

    if a.version:
        replace(tver, version, a.version.encode())
    if a.vendor:
        replace(tvendor, vendor, a.vendor.encode())
    if a.product:
        replace(tprod, product, a.product.encode())

    for spec in a.set:
        off, hexbytes = spec.split("=", 1)
        off = int(off, 0)
        new = bytes.fromhex(hexbytes)
        print("patch 0x%x: %s -> %s" % (off, bytes(image[off:off + len(new)]).hex(), new.hex()))
        image[off:off + len(new)] = new

    if a.no_fix:
        print("checksum left untouched (--no-fix): 0x%04x, trailer says 0x%04x"
              % (netflash_checksum(image), struct.unpack(">H", image[-2:])[0]))
    else:
        csum = netflash_checksum(image)
        struct.pack_into(">H", image, len(image) - 2, csum)
        print("checksum rewritten to 0x%04x" % csum)

    open(a.dst, "wb").write(image)
    print("wrote %s (%d bytes, sha256 below)" % (a.dst, len(image)))
    import hashlib
    print(hashlib.sha256(image).hexdigest())


if __name__ == "__main__":
    main()
