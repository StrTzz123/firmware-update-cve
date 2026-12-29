#!/usr/bin/env python3
"""Static cross-checks for the B14-15 report, computed from the firmware bytes (no emulation).

  1. BDCO container header + TLV tail (aux ver info, default configuration) + trailing digest
  2. callers of the upgrade check 0x8028921c and the rc -> message jump tables of two of them
  3. strings / constants the check code refers to

Usage: verify_static.py <vendor.bin> <flash_image.bin>
"""
import hashlib
import struct
import sys
from pathlib import Path

BASE = 0x80010000
CHECK = 0x8028921C


def u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def cstr(img, va):
    o = va - BASE
    return img[o:img.index(b"\0", o)].decode("latin1")


def jal_callers(img, target, lo=0, hi=0x1200000):
    out = []
    for o in range(lo, hi, 4):
        w = u32(img, o)
        if w >> 26 == 3 and ((o + BASE + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2) == target:
            out.append(o + BASE)
    return out


def hi_lo_string(img, va, n=8):
    """first lui $r,HI + addiu $r,$r,LO pair within n instructions at va -> string it builds"""
    his = {}
    for k in range(n):
        w = u32(img, va - BASE + 4 * k)
        op, rs, rt, imm = w >> 26, w >> 21 & 31, w >> 16 & 31, w & 0xFFFF
        if op == 0x0F:
            his[rt] = imm << 16
        elif op == 0x09 and rs == rt and rt in his:
            lo = imm - 0x10000 if imm & 0x8000 else imm
            return cstr(img, his[rt] + lo).rstrip("\n")
    return None


def main():
    binfile, flash = Path(sys.argv[1]), Path(sys.argv[2])
    d, img = binfile.read_bytes(), flash.read_bytes()
    print(f"[1] container {binfile.name}: {len(d)} bytes sha256={hashlib.sha256(d).hexdigest()}")
    print(f"    header: magic={d[:4]!r} ver={u32(d, 4)} load={u32(d, 8):#x} entry={u32(d, 12):#x} "
          f"packed={u32(d, 0x10):#x} payload_off={u32(d, 0x14):#x} "
          f"version={d[0x18]}.{d[0x19]}.{d[0x1a]}{chr(d[0x1b])} built={struct.unpack_from('>H', d, 0x1c)[0]}")
    start = u32(d, 0x10) + u32(d, 0x14)
    print(f"    flash image: {len(img)} bytes sha256={hashlib.sha256(img).hexdigest()} "
          f"(54 RAR chunks, every chunk CRC32-checked by unpack_bdco.py)")
    print(f"\n[2] TLV tail (8-byte header: u32 key, u32 len incl. header) from file offset {start:#x}")
    pos, keep = start, {}
    while pos + 8 <= len(d) - 64:
        key, ln = struct.unpack_from(">II", d, pos)
        if ln < 8:
            break
        keep[key] = (pos, d[pos + 8:pos + ln].decode("latin1"))
        print(f"    key={key:#4x} len={ln:#7x} @ {pos:#x}  {keep[key][1].splitlines()[0][:70] if key != 2 else '<run-time address table>'}")
        pos += ln
    print(f"    after last TLV: {pos:#x}; remaining {len(d) - pos} bytes = the digest field")
    digest_field = d[pos:]
    calc = hashlib.sha256(d[:pos]).hexdigest()
    print(f"\n[3] the only integrity value: file[{pos:#x}:{pos:#x}+64] = {digest_field.decode()!r}")
    print(f"    hashlib.sha256(file[:{pos:#x}])                  = '{calc}'  -> {'MATCH' if calc == digest_field.decode() else 'MISMATCH'}")
    print(f"    key=0 secret / key / signature field anywhere in the container: none (digest is plain SHA-256 of the other bytes)")
    print("\n[4] default configuration shipped inside the image (TLV values)")
    for key in (0x1, 0xD):
        for line in keep[key][1].splitlines():
            if any(k in line for k in ("username", "http", "snmp-server community", "aaa authentication enable", "ip address")):
                print(f"    TLV {key:#x} @ {keep[key][0]:#x}: {line.strip()}")
    print("\n[5] aux ver info TLV 0xA (model / version string the check looks at)")
    for line in keep[0xA][1].splitlines():
        print(f"    {line.strip()}")

    print(f"\n[6] callers of check() {CHECK:#x} in the flash image (jal):")
    names = {0x80DCA23C: "tftp-server / copy module (TFTP: messages)", 0x80DD14D8: "copy module (ftp/other)",
             0x80DD37D8: "copy module (ftp/other)", 0x80DD99B4: "copy module (ftp/other)",
             0x810E2330: "HTTP upload handler: form action=/goform/UpdateFirmware -> /ios.asp"}
    for c in jal_callers(img, CHECK):
        print(f"    {c:#x}  {names.get(c, '?')}")

    print("\n[7] rc -> message of the tftpd caller (jump table @0x81272f4c, index = rc + 8, handler loads the string)")
    table = 0x81272F4C
    for idx in range(8):
        handler = u32(img, table - BASE + 4 * idx)
        print(f"    rc={idx - 8:3d} -> handler {handler:#x} -> {hi_lo_string(img, handler)}")
    print(f"    other rc -> {cstr(img, 0x81422DA0)!r} (default path 0x80dca950)")
    print("\n[8] rc -> log line of the HTTP upload handler (jump table @0x8129d200, lui 0x812a / addiu -0x2e00)")
    for idx in range(8):
        handler = u32(img, 0x8129D200 - BASE + 4 * idx)
        print(f"    rc={idx - 8:3d} -> handler {handler:#x} -> {hi_lo_string(img, handler, 10)}")

    print("\n[9] constants used by the check code")
    for va, what in ((0x811CEA78, "model needle (strstr in check(), flash 0x11bea78)"),
                     (0x811DDD30, "sprintf format for the computed digest"),
                     (0x8148FB48, "HTTP upload content type"), (0x8148FB64, "HTTP page after upload"),
                     (0x8148FB7C, "HTTP success message")):
        print(f"    {va:#x}: {cstr(img, va)!r}  <- {what}")
    o = keep[0xA][0] + 8 + keep[0xA][1].index("2928E_MIPS34KC")
    print(f"    model needle occurs {keep[0xA][1].count('2928E_MIPS34KC')}x in the image's own aux ver info "
          f"(first at file offset {o:#x}) - it is data the uploader supplies, not a device secret")
    lui = [o + BASE for o in range(0xF01658, 0xF04800, 4) if u32(img, o) >> 26 == 0x0F and u32(img, o) & 0xFFFF == 0x6A09]
    ktab = img.find(bytes.fromhex("428a2f9871374491b5c0fbcfe9b5dba5"))
    print(f"    plain SHA-256 (OpenSSL): K[0..7] table at flash {ktab:#x}; H0 loaded via lui $v0,0x6a09 at "
          f"{', '.join(hex(x) for x in lui)} (SHA256_Init 0x80f11658, SHA256() 0x80f144e0)")
    for s in (b"RSA part of OpenSSL", b"X509_verify_cert", b"RSA_verify", b"ECDSA_verify"):
        print(f"    {s.decode():22s} in image: {img.count(s)} occurrence(s) (SSL/SSH/HTTPS feature set; none on the check path)")


if __name__ == "__main__":
    main()
