#!/usr/bin/env python3
"""Static evidence for the SWX2210-8G update path, regenerated from the real files (read-only).

Usage: python3 -I verify_static.py <swx2210-8g.bin> <work_dir> <evidence_dir>
  <work_dir> must contain unpack/dec.bin and unpack/app.bin (made by unpack.py).
Writes evidence/static_checks.txt and evidence/disas_*.txt (capstone, VA = 0x80000000 + file offset).
"""
import hashlib
import re
import struct
import sys
import zlib
from pathlib import Path

import capstone as cs

sys.path.insert(0, str(Path(__file__).resolve().parent))      # -I: add the script's own directory
from mips import BASE, xrefs_hi_lo                              # noqa: E402

_dis = cs.Cs(cs.CS_ARCH_MIPS, cs.CS_MODE_MIPS32 | cs.CS_MODE_BIG_ENDIAN)
RANGES = {                              # file name -> (lo VA, hi VA, what it is)
    "disas_firmup_check.txt": (0x802906C4, 0x80290800, "firmup_check 0x80290540: de-obfuscate, CRC32 trailer, magic"),
    "disas_firmup_decision.txt": (0x80290E40, 0x80290E60, "firmup_check: decision on state word 0x809e2c44 (1 = new revision)"),
    "disas_firmup_exec.txt": (0x80291124, 0x80291260, "firmup_exec 0x80291124: rom_write(0, buf, len) + reset"),
    "disas_xor_decode.txt": (0x8056C0B0, 0x8056C10C, "xor_decode 0x8056c0b0: in-place XOR with 512-byte key at 0x809c9810"),
    "disas_tftp_check.txt": (0x803F5620, 0x803F5778, "TFTP path 0x803f5600: de-obfuscate, CRC32, magic"),
    "disas_l2ms_check.txt": (0x803037B0, 0x80303874, "L2MS firmware import: de-obfuscate, CRC32, magic"),
    "disas_web_check.txt": (0x80544EE4, 0x80544F70, "Web upload path: CRC32 as received, else de-obfuscate + CRC32"),
    "disas_default_url.txt": (0x805049C0, 0x80504A00, "firmware-update settings init: default URL = hard-coded http:// URL"),
}


def main():
    raw = Path(sys.argv[1]).read_bytes()
    dec, app = (Path(sys.argv[2], "unpack", n).read_bytes() for n in ("dec.bin", "app.bin"))
    ev = Path(sys.argv[3])
    ev.mkdir(parents=True, exist_ok=True)
    out = []

    def p(s=""):
        out.append(s)

    p(f"swx2210-8g.bin {len(raw)} bytes sha256={hashlib.sha256(raw).hexdigest()}")
    p(f"de-obfuscated container {len(dec)} bytes sha256={hashlib.sha256(dec).hexdigest()}")
    p(f"application image  {len(app)} bytes sha256={hashlib.sha256(app).hexdigest()}")
    p(f"[1] XOR keystream raw[0x200:0x400] == app.bin[0x9c9810:0x9c9a10] (VA 0x809c9810): {raw[0x200:0x400] == app[0x9c9810:0x9c9a10]}"
      f"; copies of the key inside app.bin: {[hex(m.start()) for m in re.finditer(re.escape(app[0x9c9810:0x9c9a10]), app)]}")
    p(f"[2] container all-zero block dec[0x200:0x2000]: {not any(dec[0x200:0x2000])}")
    ver = struct.unpack_from(">4H", dec, 0x0C)
    p(f"[3] QT08 header: magic {dec[:4]!r}, version halfwords +0x0c {ver}, build {dec[0x18:0x30].split(bytes([0]))[0]!r}, "
      f"+0x34 {dec[0x34:0x3a]!r}, +0x50 {struct.unpack_from('<I', dec, 0x50)[0]:#x}, +0x60 {struct.unpack_from('<I', dec, 0x60)[0]:#x} "
      f"(== len-4: {struct.unpack_from('<I', dec, 0x60)[0] == len(dec) - 4})")
    p(f"[4] trailer: stored CRC32 {struct.unpack('<I', dec[-4:])[0]:#010x} (LE) == zlib.crc32(dec[:-4]) {zlib.crc32(dec[:-4]) & 0xFFFFFFFF:#010x}: "
      f"{struct.unpack('<I', dec[-4:])[0] == zlib.crc32(dec[:-4]) & 0xFFFFFFFF}")
    gz = dec.index(b"\x1f\x8b\x08")
    p(f"[5] gzip member @{gz:#x} (FLG={dec[gz + 3]:#04x}, FNAME {dec[gz + 10:dec.index(bytes([0]), gz + 10)]!r}) -> application image {len(app)} bytes")
    p("[6] CRC32 function 0x801012f4: table init 0x801012a0 (poly 0xedb88320 -> zlib-compatible), result stored little-endian")

    def jal(target):
        return [hex(BASE + m.start()) for m in re.finditer(re.escape(struct.pack(">I", 0x0C000000 | ((target >> 2) & 0x03FFFFFF))), app)]
    for name, t in (("xor_decode 0x8056c0b0", 0x8056C0B0), ("firmup_check 0x80290540", 0x80290540),
                    ("firmup_exec   0x80291124", 0x80291124), ("rom_write     0x804d17a4", 0x804D17A4)):
        p(f"[7] callers (jal) of {name}: {jal(t)}")
    for needle, label in ((b"QT08", "'QT08' literal (VA 0x80661d74)"), (b"http://www.rtpro.yamaha.co.jp/firmware/revision-up/swx2210-8g.bin",
                                                                           "default URL (VA 0x8063bfa4)")):
        refs = sorted({(a, b) for o in (m.start() for m in re.finditer(re.escape(needle), app)) if BASE + o >= 0x80610000
                       for a, b in xrefs_hi_lo(app, BASE + o)})
        p(f"[8] code references of {label}: {[(hex(a), hex(b)) for a, b in refs]}")
    p("[9] signature / key material inside the application image (case-insensitive count):")
    for pat in (rb"firmware signature", rb"ucert", rb"BEGIN PUBLIC KEY", rb"BEGIN CERTIFICATE", rb"BEGIN RSA PRIVATE KEY",
                rb"ecdsa", rb"rsa_verify", rb"RSA_verify", rb"EVP_VerifyFinal", rb"OpenSSL 1\.0\.[0-9a-z]+"):
        hits = [hex(m.start()) for m in re.finditer(pat, app, re.I)]
        p(f"    {pat.decode()!r}: {len(hits)} {hits[:6]}")
    (ev / "static_checks.txt").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    for name, (lo, hi, what) in RANGES.items():
        lines = [f"; app.bin {lo:#x}-{hi:#x} (file {lo - BASE:#x}-{hi - BASE:#x}) {what}"]
        for i in _dis.disasm(app[lo - BASE:hi - BASE], lo):
            line = f"{i.address:#010x}  {i.bytes.hex()}  {i.mnemonic:9s} {i.op_str}"
            if i.mnemonic == "lui":
                pass
            lines.append(line)
        (ev / name).write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
