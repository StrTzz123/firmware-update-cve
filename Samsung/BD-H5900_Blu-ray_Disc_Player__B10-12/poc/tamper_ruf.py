#!/usr/bin/env python3
"""tamper_ruf.py <original .RUF> <output dir>

Builds the two test images used by the emulation step (no key, no secret, nothing but MD5):

  tampered_no_md5.RUF  one byte inside the SquashFS rootfs region (offset 0x2000000, image byte
                       0xD2 -> 0x92) is changed and the shipped digest is left untouched
  tampered_remd5.RUF   the same byte change, plus the 32 hex characters between CHECKSUM_HEADER and
                       CHECKSUM_TAIL at the end of the file replaced by md5(file[0:CHECKSUM_HEADER])

usage: python3 -I tamper_ruf.py <original .RUF> <output dir>
"""
import hashlib
import os
import sys

OFF = 0x2000000            # inside the SquashFS rootfs (0x3C5BF0 .. 0x685E420)


def main(src, out_dir):
    data = open(src, "rb").read()
    hdr = data.rfind(b"CHECKSUM_HEADER")
    tail = data.rfind(b"CHECKSUM_TAIL")
    assert 0 < hdr < tail and data[hdr:tail + 13] == b"CHECKSUM_HEADER" + b"8243c6bf79b99c65ba652fd00e6de0dc" + b"CHECKSUM_TAIL"
    old, new = data[OFF], data[OFF] ^ 0x40       # flip one bit group of one rootfs byte
    os.makedirs(out_dir, exist_ok=True)
    a = os.path.join(out_dir, "tampered_no_md5.RUF")
    b = os.path.join(out_dir, "tampered_remd5.RUF")
    t = bytearray(data)
    t[OFF] = new
    open(a, "wb").write(t)
    embedded_off = hdr + len(b"CHECKSUM_HEADER")
    newmd5 = hashlib.md5(bytes(t[:hdr])).hexdigest()
    t[embedded_off:embedded_off + 32] = newmd5.encode()
    open(b, "wb").write(t)
    print(f"original size {len(data)}, CHECKSUM_HEADER @ 0x{hdr:x}, shipped md5 {data[embedded_off:embedded_off + 32].decode()}")
    print(f"md5(original[0:0x{hdr:x}])                 = {hashlib.md5(data[:hdr]).hexdigest()}")
    print(f"byte 0x{OFF:x}: 0x{old:02x} -> 0x{new:02x}")
    print(f"{os.path.basename(a)}: shipped md5 left at {data[embedded_off:embedded_off + 32].decode()}, "
          f"real md5 {hashlib.md5(bytes(t[:hdr])).hexdigest()}  (differs -> must be rejected)")
    print(f"{os.path.basename(b)}: shipped md5 rewritten to {newmd5}  (== real md5 -> attacker-'signed')")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
