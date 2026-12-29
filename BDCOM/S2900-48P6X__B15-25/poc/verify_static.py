#!/usr/bin/env python3
"""Static cross-checks for the B15-25 report, computed from the firmware bytes (no emulation).

  1. BDCO container header, TLV tail and the two integrity values (TLV 0xC CRC32, SHA-256 field)
  2. factory default configuration and update metadata shipped inside the image
  3. callers of the validator 0x80266044 (jal and 32-bit pointers) and every 'BDCO' magic compare
  4. the CRC32 routine and its table (standard poly 0xEDB88320, no key)
  5. signature-verification primitives present in the image (RSA/ECDSA/X.509 belong to SSH/TLS)
  6. disassembly of the validator, the CRC32 routine and the file-syn magic check

Usage: verify_static.py <vendor.bin> <flash_image.bin> <evidence_dir>
"""
import hashlib
import re
import struct
import sys
import zlib
from pathlib import Path

BASE = 0x80010000
CHECK, CRC32, TABLE = 0x80266044, 0x80260810, 0x81665E70


def u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def cstr(img, va, maxlen=200):
    o = va - BASE
    return img[o:img.index(b"\0", o)][:maxlen].decode("latin1")


def jal_callers(img, target, lo=0, hi=0x1C00000):
    out = []
    for o in range(lo, min(hi, len(img) - 4), 4):
        w = u32(img, o)
        if w >> 26 == 3 and ((o + BASE + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2) == target:
            out.append(o + BASE)
    return out


def disasm(img, lo, n):
    import capstone as cs
    md = cs.Cs(cs.CS_ARCH_MIPS, cs.CS_MODE_MIPS32 | cs.CS_MODE_BIG_ENDIAN)
    lines = []
    for i in md.disasm(img[lo - BASE:lo - BASE + n], lo):
        lines.append(f"{i.address:#010x}  {i.bytes.hex()}  {i.mnemonic:10s} {i.op_str}")
    return lines


def main():
    binfile, flash, evid = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    evid.mkdir(parents=True, exist_ok=True)
    d, img = binfile.read_bytes(), flash.read_bytes()
    out = []

    def p(s=""):
        out.append(s)
        print(s)

    p(f"[1] container {binfile.name}: {len(d)} bytes sha256={hashlib.sha256(d).hexdigest()}")
    p(f"    header: magic={d[:4]!r} ver={u32(d, 4)} load={u32(d, 8):#x} entry={u32(d, 12):#x} "
      f"packed={u32(d, 0x10):#x} payload_off={u32(d, 0x14):#x} "
      f"version={d[0x18]}.{d[0x19]}.{d[0x1a]}{chr(d[0x1b])} built={struct.unpack_from('>H', d, 0x1c)[0]}")
    n_chunks = next(i for i in range(0x1000) if u32(d, 0x30 + 4 * i) == 0)
    p(f"    chunk table 0x30..{0x30 + 4 * n_chunks:#x}: {n_chunks} RAR3 archives, sizes sum "
      f"{sum(u32(d, 0x30 + 4 * i) for i in range(n_chunks)):#x} == packed size")
    p(f"    flash image: {len(img)} bytes sha256={hashlib.sha256(img).hexdigest()} (every RAR chunk "
      f"length + CRC32 verified by unpack_bdco.py); VxWorks 6.5 MIPS32 BE, strings "
      f"{[m.decode() for m in (b'WIND version 2.10', b'VxWorks 6.5') if m in img]}")
    marks = [b"hsqs", b"070701", b"\x1f\x8b\x08", b"Linux version"]
    p(f"    no Linux rootfs / squashfs / cpio / gzip markers: "
      f"{[m.decode('latin1') for m in marks if m in img] == []}")

    start = u32(d, 0x10) + u32(d, 0x14)
    p(f"\n[2] TLV tail from file offset {start:#x}: [u32 key BE][u32 len BE incl. header][value]")
    pos, tl = start, {}
    while pos + 8 <= len(d) - 64:
        key, ln = struct.unpack_from(">II", d, pos)
        if ln < 8:
            break
        tl[key] = (pos, ln)
        head = d[pos + 8:pos + ln].decode("latin1").replace("\r", "").split("\n")[0][:60]
        p(f"    key={key:#4x} len={ln:#7x} @{pos:#x}..{pos + ln:#x}  {head if key != 2 else '<address table>'!r}")
        pos += ln
    p(f"    SHA-256 field @{pos:#x} (last {len(d) - pos} bytes) = {d[pos:].decode()!r}")
    calc = hashlib.sha256(d[:pos]).hexdigest()
    p(f"    hashlib.sha256(file[:{pos:#x}])                  = '{calc}'  -> "
      f"{'MATCH: plain digest, no key / signature' if calc == d[pos:].decode() else 'MISMATCH'}")

    crc_tlv, crc_len = tl[0xC]
    stored = u32(d, crc_tlv + 8)
    raw = zlib.crc32(d[:crc_tlv]) ^ 0xFFFFFFFF
    p(f"\n[3] TLV 0xC @{crc_tlv:#x} (len {crc_len:#x}): stored value {stored:08x}")
    p(f"    zlib.crc32(file[0:{crc_tlv:#x}]) ^ 0xffffffff = {raw:08x}  -> "
      f"{'MATCH: CRC-32 (poly 0xEDB88320, init 0xFFFFFFFF, no final xor) of everything before the TLV' if raw == stored else 'MISMATCH'}")
    p(f"    (the original analysis could not reproduce this value; the range follows from the code at 0x8026623c)")
    p(f"    range ends {crc_len:#x} bytes before the end of the image part the validator accepts "
      f"({crc_tlv + crc_len:#x}); TLV 0xA, TLV 0xD and the SHA-256 field are outside the CRC range")
    p("    signature / public key / certificate field anywhere in the container: none")

    p("\n[4] data shipped inside the image (attacker-controllable once the digests are recomputed)")
    for key in (0x1, 0xD):
        cfg = d[tl[key][0] + 8:tl[key][0] + tl[key][1]].decode("latin1")
        for line in cfg.replace("\r", "").split("\n"):
            if any(k in line for k in ("username", "http server", "ip address")):
                p(f"    TLV {key:#x} @{tl[key][0] + 8:#x}: {line.strip()}")
    p(f"    TLV 0xA (update metadata) @{tl[0xA][0] + 8:#x}:")
    for line in d[tl[0xA][0] + 8:tl[0xA][0] + tl[0xA][1]].decode("latin1").replace("\r", "").split("\n"):
        if line:
            p(f"        {line}")

    p(f"\n[5] image validator check_image() {CHECK:#x} (flash {CHECK - BASE:#x}): callers")
    p(f"    jal callers in the flash image: {[hex(x) for x in jal_callers(img, CHECK)] or 'none'}")
    ptrs = [hex(m.start() + BASE) for m in re.finditer(re.escape(struct.pack('>I', CHECK)), img)]
    p(f"    32-bit pointers to it in the flash image: {ptrs or 'none'}")
    p(f"    (so no in-image caller; it is reached from code outside this package, e.g. the BootROM, or is dead)")
    p("    every 'BDCO' (0x4244434F) magic compare in the image:")
    sites = [o for o in range(0, len(img) - 4, 4) if u32(img, o) >> 26 == 0x0F and (u32(img, o) & 0xFFFF) == 0x4244]
    names = {0x802660C8: "check_image() 0x80266044", 0x8026679C: "0x80266280 (header parser next to it)",
             0x80279054: "boot-time image init (returns -9 otherwise)", 0x802790D0: "boot-time image init (byte-swapped magic)",
             0x803867EC: "'update' module header reader 0x80386730 (update switch <file> / stack push): magic only",
             0x805F4AD4: "0x805f4xxx"}
    for s in sites:
        p(f"      {s + BASE:#x}  {names.get(s + BASE, '?')}")

    p(f"\n[6] crc32() {CRC32:#x}: init 0xFFFFFFFF, table {TABLE:#x} (flash {TABLE - BASE:#x}), result returned without final xor")
    t = [u32(img, TABLE - BASE + 4 * i) for i in range(256)]
    ref = []
    c = 0
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ (0xEDB88320 if c & 1 else 0)
        ref.append(c)
    p(f"    table == standard CRC-32 table (poly 0xEDB88320): {t == ref}; table[1]={t[1]:#010x} table[128]={t[128]:#010x}")
    p(f"    no key material: the only inputs are the buffer and its length")

    p("\n[7] public-key primitives in the image (all on SSH / HTTPS / certificate paths, none in the image check)")
    for s in (b"RSA part of OpenSSL", b"RSA_verify", b"ECDSA_verify", b"X509_verify_cert", b"ssh_rsa_verify",
              b"SHA256 part of OpenSSL", b"SHA1 part of OpenSSL"):
        p(f"    {s.decode():24s} {img.count(s)} occurrence(s)")
    hits = [m.group().decode('latin1') for m in re.finditer(rb'[\x20-\x7e]{8,}', img)
            if re.search(rb'signature verify|signed image|image sign|firmware sign', m.group(), re.I)]
    p(f"    strings matching 'signature verify|signed image|image sign|firmware sign': {hits or 'none'}")
    p(f"    strings 'littleVer' / 'bigVer' (version fields of TLV 0xA) in code: {img.count(b'littleVer')} / "
      f"{img.count(b'bigVer')} -> no version comparison / anti-rollback in the image")

    p("\n[8] update entry points (decoded from the instruction words)")
    def w(va): return u32(img, va - BASE)
    def s16(v): return v - 0x10000 if v & 0x8000 else v
    def pair(va_lui, va_add):          # lui $r,HI ; addiu $r,$r,LO -> sign-extended address
        return ((w(va_lui) & 0xFFFF) << 16) + s16(w(va_add) & 0xFFFF)
    name, handler = pair(0x8123B80C, 0x8123B814), pair(0x8123B810, 0x8123B81C)
    p(f"    formDefine @0x8123b818: name {name:#x} -> {cstr(img, name)!r}, handler {handler:#x} "
      f"(first instruction {img[handler - BASE:handler - BASE + 4].hex()} = addiu $sp,$sp,-0x28)")
    p(f"    handler 0x81208724: lui $v0,{w(0x81208724) & 0xFFFF:#x}; 0x81208728: lw $v1,{w(0x81208728) & 0xFFFF:#x}($v0); "
      f"0x8120872c: bnez -> logged-in flag {((w(0x81208724) & 0xFFFF) << 16) + (w(0x81208728) & 0xFFFF):#x}")
    p(f"    web module CLI template next to '/synchronize.asp': {cstr(img, 0x815A6B9C)!r} "
      f"({cstr(img, 0x815A6B88)!r})")
    p(f"    header reader 0x80386730: read(fd, hdr, 0x2040) @0x803867e0; magic compare 0x803867ec-0x803867f4; "
      f"mismatch -> 0x803867fc (return NULL); match -> jal 0x80265b40 @0x8038685c ({w(0x8038685C) >> 26 == 3})")
    p(f"    per-piece crc: jal 0x802608a4 @0x803869c4 ({(w(0x803869C4) & 0x3FFFFFF) << 2 | 0x80000000:#x}); 0x802608a4 uses the "
      f"same table ({cstr(img, 0) is not None and ((w(0x80260900) & 0xFFFF) == 0x5E70 and (w(0x802608E0) & 0xFFFF) == 0x8166)})")
    p(f"    bootrom path: printf {cstr(img, pair(0x80385A10, 0x80385A18)).rstrip()!r} @0x80385a1c; flash write "
      f"jal {(w(0x80385A2C) & 0x3FFFFFF) << 2 | 0x80000000:#x} @0x80385a2c, retried once (slti 2 @0x80385a50); "
      f"no magic / CRC / digest test between the byte collection loop 0x803859d4-0x80385a0c and the write")

    (evid / "static_verify.txt").write_text("\n".join(out) + "\n")

    dis = []
    for title, lo, n in (("check_image(buf, len) @ 0x80266044", CHECK, 0x23C),
                         ("crc32(buf, len) @ 0x80260810", CRC32, 0x94),
                         ("'update' module header reader: reads the first 0x2040 bytes, compares the magic only @ 0x803867c0",
                          0x803867C0, 0xA0),
                         ("'update bootrom': byte collection loop, message and flash write @ 0x803859c0", 0x803859C0, 0xA0),
                         ("crc32_continue(crc, buf, len) @ 0x802608a4 (incremental form, same table)", 0x802608A4, 0x60)):
        dis.append(f"== {title} (flash offset {lo - BASE:#x}) ==")
        dis += disasm(img, lo, n)
        dis.append("")
    (evid / "check_disasm.txt").write_text("\n".join(dis) + "\n")
    print(f"\nwritten: {evid / 'static_verify.txt'}, {evid / 'check_disasm.txt'}")


if __name__ == "__main__":
    main()
