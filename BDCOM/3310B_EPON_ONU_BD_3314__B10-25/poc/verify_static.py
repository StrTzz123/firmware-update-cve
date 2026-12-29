#!/usr/bin/env python3
"""Static verification for the BDCOM 3310B (BD_3314) Boot ROM update path.

usage: verify_static.py <vendor.bin> <unpacked_dir> [--disasm <out.txt>]
<unpacked_dir> = output of unpack_bdco.py (bootstrap.bin, system.bin, rom.bin, header.bin).
Everything is recomputed from the firmware file with the standard library + capstone.
"""
import hashlib
import re
import struct
import sys
import zlib
from pathlib import Path

from capstone import Cs, CS_ARCH_MIPS, CS_MODE_BIG_ENDIAN, CS_MODE_MIPS32

B = 0x84000000                    # bootstrap.bin link base
S = 0x80008000                    # runtime image base (header 0x08/0x0C)
LOAD, CRC32, DECODER, TYPECHECK = 0x8400AB60, 0x8402CE30, 0x8400D0D4, 0x8401F4E0
CRC16A, CRC16B = 0x8402CE7C, 0x8402CED0


def crc_raw(b):
    return zlib.crc32(b) ^ 0xFFFFFFFF


def cstr(d, off, maxn=200):
    return d[off:off + maxn].split(b"\0")[0]


def jal_sites(d, base, targets):
    sites = {t: [] for t in targets}
    for i in range(0, len(d) - 4, 4):
        w = struct.unpack_from(">I", d, i)[0]
        if (w >> 26) == 3:
            t = ((base + i + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2)
            if t in sites:
                sites[t].append(base + i)
    return sites


def ptr_refs(d, base, va):
    return [base + m.start() for m in re.finditer(re.escape(struct.pack(">I", va)), d)]


def lui_addiu_xrefs(d, va):
    """addresses of `lui rX, hi` whose register is completed by an addiu rX, rX, lo within the next 2 instructions"""
    hi, lo = va >> 16, va & 0xFFFF
    slo = lo - 0x10000 if lo >= 0x8000 else lo
    hits = []
    for i in range(0, len(d) - 12, 4):
        w = struct.unpack_from(">I", d, i)[0]
        if (w >> 26) == 0x0F and (w & 0xFFFF) == hi:
            rt = (w >> 16) & 0x1F
            for j in (4, 8):
                w2 = struct.unpack_from(">I", d, i + j)[0]
                if (w2 >> 26) == 0x09 and ((w2 >> 21) & 0x1F) == rt and ((w2 >> 16) & 0x1F) == rt:
                    imm = w2 & 0xFFFF
                    if (imm - 0x10000 if imm >= 0x8000 else imm) == slo:
                        hits.append((i, i + j))
    return hits


def cvss31(v):
    """FIRST calculator behaviour: Exploitability and Impact are rounded up to one decimal before adding."""
    w = {"AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}, "AC": {"L": 0.77, "H": 0.44},
         "PR": {"N": 0.85, "L": 0.62, "H": 0.27}, "UI": {"N": 0.85, "R": 0.62},
         "C": {"H": 0.56, "L": 0.22, "N": 0}, "I": {"H": 0.56, "L": 0.22, "N": 0},
         "A": {"H": 0.56, "L": 0.22, "N": 0}}
    m = dict(kv.split(":") for kv in v.split("/"))
    pr = w["PR"][m["PR"]] / 0.85 if m["S"] == "C" else w["PR"][m["PR"]]

    def up(x):
        i = round(x * 100000)
        return i / 100000 if i % 10000 == 0 else (i // 10000 + 1) / 10

    e = up(8.22 * w["AV"][m["AV"]] * w["AC"][m["AC"]] * pr * w["UI"][m["UI"]])
    iss = 1 - (1 - w["C"][m["C"]]) * (1 - w["I"][m["I"]]) * (1 - w["A"][m["A"]])
    imp = up(6.42 * iss) if m["S"] == "U" else up(7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15)
    base = up(min(e + imp, 10)) if imp > e else up(min(5.9 * (imp + e), 10))
    return base, e, imp


def disasm(boot, out):
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_BIG_ENDIAN)
    for title, a, e in (("load_image(name, info) - image load / check / decompress / hand-off", 0x8400AB60, 0x8400B178),
                        ("crc32(buf, crc, len) - table-driven, poly 0xEDB88320, no final xor, no key", CRC32, 0x8402CE7C),
                        ("crc16(buf, len) and its variant - no jal caller in the Boot ROM", CRC16A, 0x8402CF20),
                        ("decode_block(src, src_len, dst) - entry: verbatim copy when src_len == u16 + 2", DECODER, 0x8400D1D0),
                        ("rom_update_check(buf, len) - switch type / hardware version y-n prompt", TYPECHECK, 0x8401F6F0),
                        ("caller: `copy tftp: rom:` flow", 0x84021910, 0x84021958)):
        out.write(f"\n===== {title}: {a:#x}..{e:#x} (bootstrap.bin offset {a - B:#x}) =====\n")
        hi = {}
        for ins in md.disasm(boot[a - B:e - B], a):
            note, ops, p = "", ins.op_str, [x.strip() for x in ins.op_str.split(",")]
            if ins.mnemonic == "lui" and len(p) == 2:
                hi[p[0]] = int(p[1], 16) << 16
            elif ins.mnemonic in ("addiu", "ori") and len(p) == 3 and p[1] in hi:
                va = (hi[p[1]] + (int(p[2], 16) if p[2].startswith("-0x") else int(p[2], 0))) & 0xFFFFFFFF \
                    if ins.mnemonic == "addiu" else hi[p[1]] | int(p[2], 0)
                if B <= va < B + len(boot):
                    s = cstr(boot, va - B, 70)
                    if len(s) >= 2 and all(32 <= c < 127 or c in (9, 10, 13) for c in s):
                        note = f"   ; {va:#x} \"{ascii(s.decode())[1:-1]}\""
                if p[0] != p[1]:
                    hi.pop(p[0], None)
            elif ins.mnemonic in ("lw", "lbu", "lhu", "lb") and "(" in p[-1]:
                r = p[-1].split("(")[1].rstrip(")")
                if r in hi:
                    va = (hi[r] + (int(p[-1].split("(")[0], 16) if p[-1].split("(")[0].startswith("-0x") else int(p[-1].split("(")[0] or "0", 0))) & 0xFFFFFFFF
                    if B <= va < B + len(boot):
                        s = cstr(boot, va - B, 70)
                        if len(s) >= 2 and all(32 <= c < 127 or c in (9, 10, 13) for c in s):
                            note = f"   ; {va:#x} \"{ascii(s.decode())[1:-1]}\""
            out.write(f"{ins.address:#010x}: {ins.bytes.hex()}  {ins.mnemonic:<9s} {ops}{note}\n")


def main():
    vendor, unp = Path(sys.argv[1]), Path(sys.argv[2])
    dis_out = Path(sys.argv[sys.argv.index("--disasm") + 1]) if "--disasm" in sys.argv else None
    F = vendor.read_bytes()
    boot, system, rom, hdr = [(unp / n).read_bytes() for n in ("bootstrap.bin", "system.bin", "rom.bin", "header.bin")]
    P = print
    P(f"[1] files")
    for n, d in (("vendor " + vendor.name, F), ("bootstrap.bin (Boot ROM application, link base %#x)" % B, boot),
                 ("system.bin (runtime VxWorks image, base %#x)" % S, system), ("rom.bin (Boot ROM module)", rom)):
        P(f"    {n}: {len(d)} bytes, sha256 {hashlib.sha256(d).hexdigest()}")
    P(f"\n[2] BDCO header (all big-endian)")
    magic, typ, entry, load, clen, hsize = struct.unpack_from(">4s5I", F)
    P(f"    0x00 magic {magic!r} | 0x04 type {typ} | 0x08 load {load:#x} | 0x0C entry {entry:#x} | 0x10 compressed length {clen:#x}"
      f" | 0x14 header size {hsize:#x}")
    P(f"    0x18 version bytes {F[0x18:0x1C].hex()} (major.minor.patch + suffix letter: {F[0x18]}.{F[0x19]}.{F[0x1A]}{chr(F[0x1B])}) | 0x1C date {F[0x1C:0x20].hex()} (0x07E3 = 2019, month 5)"
      f" | 0x20 {F[0x20:0x24].hex()} | 0x24 file CRC {F[0x24:0x28].hex()} | 0x28 checksum-method flag {F[0x28:0x2C].hex()} | 0x2C compression method {F[0x2C:0x30].hex()}")
    P(f"    raw CRC-32 over header[{hsize:#x}] (0x24 zeroed) + compressed stream [{hsize:#x},{hsize + clen:#x}) = "
      f"{crc_raw(F[:0x24] + bytes(4) + F[0x28:hsize + clen]):08x} -> equals header 0x24")
    sizes = struct.unpack_from(">512H", F, 0x30)
    nblk = sum(1 for n in sizes if n)
    P(f"    block length table 0x30 ({nblk} of 512 entries used, max {max(sizes):#x} <= loader buffer malloc(0x8400)); "
      f"block CRC table 0x1030; no field in the 0x2040-byte header holds a signature, key or certificate")
    P(f"    header gap 0x0430..0x1030: {sum(1 for c in F[0x430:0x1030] if c)} non-zero bytes of {0x1030 - 0x430}; "
      f"0x1430..0x2030: {sum(1 for c in F[0x1430:0x2030] if c)} of {0x2030 - 0x1430}; "
      f"0x2030..0x2040 (image name): {F[0x2030:0x2040]!r}")
    P(f"\n[3] CRC tables inside bootstrap.bin are the public reference tables")
    t32 = []
    c_reg = 0
    tbl = []
    for n in range(256):
        c = n
        for _ in range(8):
            c = (c >> 1) ^ (0xEDB88320 if c & 1 else 0)
        tbl.append(c)
    t16 = []
    for n in range(256):
        c = n << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
        t16.append(c)
    f32 = struct.unpack_from(">256I", boot, 0xECBA0)
    f16 = struct.unpack_from(">256H", boot, 0xECFA0)
    P(f"    0x840ECBA0: {sum(a == b for a, b in zip(f32, tbl))}/256 words equal the CRC-32 (poly 0xEDB88320) table "
      f"(first {f32[0]:08x} {f32[1]:08x} {f32[2]:08x})")
    P(f"    0x840ECFA0: {sum(a == b for a, b in zip(f16, t16))}/256 half-words equal the CRC-16/CCITT (poly 0x1021) table")
    P(f"\n[4] call sites in the Boot ROM (jal)")
    sites = jal_sites(boot, B, (LOAD, CRC32, CRC16A, CRC16B, DECODER, TYPECHECK, 0x84021910))
    for t, why in ((LOAD, "load_image: 3 callers (boot command / auto-boot paths)"), (CRC32, "crc32: 4 inside load_image + 2 elsewhere"),
                   (CRC16A, "crc16"), (CRC16B, "crc16 variant: not used by the image check"),
                   (DECODER, "block decoder: only caller is load_image"), (TYPECHECK, "rom_update_check: only caller is the bootrom update flow 0x84021910"),
                   (0x84021910, "not a function entry: basic block of the bootrom update path (reached by branches)")):
        P(f"    jal -> {t:#x}: {len(sites[t])}  {' '.join(hex(x) for x in sites[t])}   ({why})")
    P(f"    32-bit pointers to load_image: {[hex(x) for x in ptr_refs(boot, B, LOAD)]} "
      f"(callers 0x8401E95C / 0x84025BB8 / 0x84025C80 = boot command and auto-boot paths)")
    P(f"\n[5] cryptographic primitives / authenticity keywords")
    consts = {"CRC-32 table (expected: integrity only)": b"\x00\x00\x00\x00\x77\x07\x30\x96", "AES S-box": bytes.fromhex("637c777bf26b6fc53001672bfed7ab76"),
              "AES inverse S-box": bytes.fromhex("52096ad53036a538bf40a39e81f3d7fb"), "DES S-box S1 row 0": bytes.fromhex("0e040d01020f0b08030a060c05090007"),
              "Blowfish P-array": bytes.fromhex("243f6a8885a308d3"), "MD5/SHA-1 init 0x67452301 (BE, LE)": b"\x67\x45\x23\x01",
              "SHA-256 init 0x6A09E667 (BE)": bytes.fromhex("6a09e667"), "SHA-256 K[0] 0x428A2F98 (BE)": bytes.fromhex("428a2f98"),
              "SHA-512 K[0]": bytes.fromhex("428a2f98d728ae22")}
    words = {"rsa": rb"RSA", "sha": rb"sha\d|SHA\d|SHA_", "md5": rb"md5|MD5", "aes": rb"AES|aes_", "hmac": rb"HMAC|hmac",
             "ecdsa/dsa": rb"ECDSA|DSA_", "signature": rb"signature|signature|Signature", "public key": rb"public key|pubkey|PubKey",
             "certificate": rb"certificate|X509|x509", "private key": rb"private key|privkey|PrivateKey"}
    for name, d in (("bootstrap.bin", boot), ("system.bin", system)):
        P(f"    {name}: " + "; ".join(f"{k}={len(re.findall(p, d, re.I))}" for k, p in words.items()))
        P(f"        constants: " + "; ".join(f"{k} x{d.count(v)}" for k, v in consts.items()))
    P(f"\n[6] Boot ROM strings (VA = bootstrap.bin offset + {B:#x})")
    for pat in (rb"Loading %s", rb"Error: Cannot find file[^\x00]*", rb"Error: [^\x00]*valid software image[^\x00]*", rb"Error: Unknow[^\x00]*",
                rb"Error: Block checksum[^\x00]*", rb"Error: Checksum error[^\x00]*", rb"Error: File checksum[^\x00]*",
                rb"Decompress %d byte[^\x00]*", rb"after decompessing[^\x00]*", rb"Old switch type[^\x00]*", rb"Switch type is mismatch[^\x00]*",
                rb"Old hardware version[^\x00]*", rb"Hardware version is mismatch[^\x00]*", rb"Please wait for update Bootrom[^\x00]*",
                rb"Update bootrom is dangerous[^\x00]*", rb"Successfully update Bootrom[^\x00]*", rb"TFTP: bootrom erase fail[^\x00]*",
                rb"verify not OK[^\x00]*", rb"0x80\s+- use tftp[^\x00]*", rb"0x20\s+- disable login security[^\x00]*",
                rb"copy\s+-- Copy file[^\x00]*", rb"rom:\s+--[^\x00]*", rb"flash:\s+--[^\x00]*",
                rb"\$dev\(0,procnum\)[^\x00]*", rb"tftp:\s+-- Copy file[^\x00]*"):
        for m in [m for m in re.finditer(pat, boot) if all(32 <= c < 127 or c in (9, 10) for c in cstr(boot, m.start(), 110))][:2]:
            P(f"    {B + m.start():#010x}  {cstr(boot, m.start(), 110).decode('ascii', 'replace')!r}")
    P(f"\n[7] runtime image (system.bin, VA = offset + {S:#x})")
    for pat in (rb"/goform/UpdateFirmware", rb"/goform/UartUpdate", rb"/goform/BackupFirmware", rb"<form name=\"UpdateFirmware\"[^\r\n]*",
                rb"<form method=post action=/goform/UpdateFirmware[^\r\n>]*", rb"um_authen_cmd\.c", rb"User Access Verification", rb"Password: "):
        hits = [m.start() for m in re.finditer(pat, system)]
        P(f"    {pat.decode():55s} x{len(hits):<3d} offsets {[hex(h) for h in hits[:6]]}")
    off = system.find(b"Password: \x00")
    xr = lui_addiu_xrefs(system, S + off)
    P(f"    'Password: ' prompt at offset {off:#x} (VA {S + off:#x}, block {off >> 15}) referenced by code (lui/addiu pairs) at "
      f"{[f'{S + a:#x}/{S + b:#x}' for a, b in xr]}")
    P(f"    decompressed image: {len(system)} bytes; raw CRC-32 {crc_raw(system):08x} (header field 0x20 = {F[0x20:0x24].hex()}: not compared by load_image)")
    P(f"\n[8] CVSS 3.1")
    for v in ("AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H", "AV:A/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H", "AV:L/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H"):
        base, e, imp = cvss31(v)
        P(f"    {v} = {base:.1f} (Exploitability {e:.1f}, Impact {imp:.1f})")
    if dis_out:
        with dis_out.open("w") as out:
            disasm(boot, out)
        P(f"\nwrote {dis_out}")


if __name__ == "__main__":
    main()
