#!/usr/bin/env python3
"""B07-23: statically re-derive the 7-Zip password exactly as thanos does (read-only).

thanos@0x401604: key[i]  = .data[0x41a1b0 + i] ^ 0x22   for i in 0..15
thanos@0x4028c0: AES_set_decrypt_key(key, 128, &aeskey)
thanos@0x4028dc: AES_decrypt(.data + 0x41a1c0, plaintext(.bss 0x41a238), &aeskey)   (AES-128-ECB, single block)
thanos@0x4028e0: plaintext[8..15] = 0
"""
import sys
from Crypto.Cipher import AES

path = sys.argv[1]
b = open(path, "rb").read()
# RW LOAD segment: p_vaddr 0x419db8 @ p_offset 0x9db8 => file offset = vaddr - 0x410000
def off(v):
    return v - 0x410000   # p_vaddr 0x419db8 @ p_offset 0x9db8

obf = b[off(0x41A1B0): off(0x41A1B0) + 16]
key = bytes(x ^ 0x22 for x in obf)
ct = b[off(0x41A1C0): off(0x41A1C0) + 16]
print("thanos .data @0x41a1b0 (obfuscated) :", obf.hex())
print("XOR 0x22 -> AES-128 key             :", key, key.hex())
print("thanos .data @0x41a1c0 (ciphertext) :", ct.hex())
pt = AES.new(key, AES.MODE_ECB).decrypt(ct)
print("AES-128-ECB decrypt (raw 16 bytes)  :", pt.hex())
print("  as bytes                          :", pt)
pwd = pt[:8] + b"\x00" * 8   # thanos zeroes bytes 8..15 at 0x4028ec
print("after zeroing bytes 8..15           :", pwd)
print("=> password (C string at .bss 0x41a238): %r" % pwd.split(b"\x00")[0].decode())
