#!/usr/bin/env python3
"""B16-27 / TRENDnet TEG-524WS: split the vendor .hex images into 0x40-byte-header
chunks and recompute the only integrity value the updater checks.

Header layout (big-endian, 64 bytes), as parsed by CmFirmwareVerifyChecksum /
CmFirmwareCheckHeader in /usr/bin/ISS.exe:

  0x00 u32   checksum  = sum of all payload bytes, truncated to 32 bits
  0x04 char[16] product / model name ("TRENDNET" or "TEG-524WS")
  0x14 u32   constant 2 (format revision, never checked)
  0x18 char[16] partition name; must be "boot", "os" or "squashfs" (strcmp)
  0x28 u8    section id (0 boot, 3 os, 4 squashfs; never checked)
  0x29 u8    header size (0x40; also the start offset of the checksummed payload)
  0x2A u8    1 = payload is an AES Crypt container (V3.x), 0 = plaintext
  0x2B u8    type magic, must be 0 or 2 (failure text: "Customer signature error!")
  0x2C u32   board-version bitmask (official images: 4)
  0x30 u32   payload size
  0x34 char[12] ASCII load address ("0x80224000")

Each payload ends with a 32-byte trailer: version string (e.g. "2.10.024"),
"CAMEOTAG", 00 00 00 01 and a 4-byte value.

Usage: unpack_check.py <vendor.zip> <outdir>
Writes <outdir>/<image>_<name>.bin for every chunk and prints a table.
"""
import hashlib
import os
import struct
import sys
import zipfile

HDR = 0x40
FMT = ">I16sI16sBBBBII12s"


def zstr(b):
    return b.split(b"\0", 1)[0].decode("latin1")


def byte_sum(payload):
    return sum(payload) & 0xFFFFFFFF


def parse_chunks(blob):
    """Split a vendor .hex image into its header/payload chunks."""
    off = 0
    out = []
    while off + HDR <= len(blob):
        (magic, product, w14, name, section, hsize, enc, typ, board, size,
         loadaddr) = struct.unpack(FMT, blob[off:off + HDR])
        if hsize != HDR or off + HDR + size > len(blob):
            raise ValueError("bad chunk header at %#x" % off)
        out.append(dict(off=off, magic=magic, product=zstr(product), w14=w14,
                        name=zstr(name), section=section, hsize=hsize, enc=enc,
                        typ=typ, board=board, size=size, loadaddr=loadaddr,
                        payload=blob[off + HDR:off + HDR + size]))
        off += HDR + size
    return out, off


def build_chunk(product, name, section, enc, typ, board, loadaddr, payload,
                fix_checksum=True, magic=None):
    """Assemble one chunk.  With fix_checksum the forgeable byte-sum is recomputed
    (what an attacker does); without it the header sum is left stale (control)."""
    total = byte_sum(payload) if fix_checksum or magic is None else magic
    hdr = struct.pack(FMT, total, product.encode().ljust(16, b"\0"), 2,
                      name.encode().ljust(16, b"\0"), section, HDR, enc, typ, board,
                      len(payload), loadaddr[:12].ljust(12, b"\0"))
    return hdr + payload


def main():
    zpath, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    print("zip sha256 %s" % hashlib.sha256(open(zpath, "rb").read()).hexdigest())
    zf = zipfile.ZipFile(zpath)
    for zi in zf.infolist():
        print("  %-34s %10d" % (zi.filename, zi.file_size))
    for zi in zf.infolist():
        if not zi.filename.lower().endswith(".hex"):
            continue
        blob = zf.read(zi)
        print("\n== %s (%d bytes)" % (zi.filename, len(blob)))
        chunks, end = parse_chunks(blob)
        for c in chunks:
            s = byte_sum(c["payload"])
            print("  @%-8d %-9s size=%-9d hdr.sum=%08x calc.sum=%08x %-8s enc=%d type=%d "
                  "board=%d load=%-10s product=%s tail=%r" % (
                      c["off"], c["name"], c["size"], c["magic"], s,
                      "MATCH" if s == c["magic"] else "MISMATCH",
                      c["enc"], c["typ"], c["board"], zstr(c["loadaddr"]),
                      c["product"], c["payload"][-0x20:-0x14]))
            base = os.path.splitext(os.path.basename(zi.filename))[0]
            with open(os.path.join(outdir, "%s_%s.bin" % (base, c["name"])), "wb") as f:
                f.write(c["payload"])
        print("  chunks: %d, consumed %d of %d bytes" % (len(chunks), end, len(blob)))


if __name__ == "__main__":
    main()
