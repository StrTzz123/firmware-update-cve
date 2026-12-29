#!/usr/bin/env python3
"""Offline reproduction of the DFL-870 FPKG signature / CRC (read-only)."""
import sys, hashlib, struct
img = open(sys.argv[1], 'rb').read()
pe = open(sys.argv[2], 'rb').read()
# hard-coded modulus (hex string) at fwcore VA 0x10D761F4 -> file off 0xD761F4 (.rdata raw==RVA)
mod_hex = pe[0xd761f4:0xd761f4+512].decode()
assert mod_hex.startswith("ACE8C6A85F71343E") and all(c in "0123456789ABCDEF" for c in mod_hex), mod_hex[:40]
n = int(mod_hex, 16)
e = int(pe[0xaf6878:0xaf6878+5].decode(), 16)
sig = img[0x127f459:0x127f459+256]
assert img[0x127f449:0x127f452] == b"signature"
print("modulus bits      :", n.bit_length(), " e =", e)
print("signature entry   : file off 0x127F459, %d bytes" % len(sig))
m = pow(int.from_bytes(sig, 'big'), e, n)
out = m.to_bytes(256, 'big')
print("RSA out (first 16):", out[:16].hex(), " ... zero prefix bytes:", len(out) - len(out.lstrip(b'\0')))
print("RSA out last 20   :", out[-20:].hex())
sha = hashlib.sha1(img[:0x127f43d]).digest()
print("SHA-1(img[0:0x127f43d)):", sha.hex())
print("MATCH             :", out[-20:] == sha)
# Device CRC: poly 0x04C11DB7, init 0, no reflection / final xor, and the table built by fwcore
# 0x1028BA80 keeps only the LOW BYTE of each 32-bit table entry ("mov [edx+edi], al").
TABLE = []
for i in range(256):
    c = i << 24
    for _ in range(8):
        c = ((c << 1) ^ 0x04C11DB7) & 0xffffffff if c & 0x80000000 else (c << 1) & 0xffffffff
    TABLE.append(c)
def crc32_mpeg2(data, table):
    crc = 0
    for b in data:
        crc = ((crc << 8) & 0xffffffff) ^ table[((crc >> 24) ^ b) & 0xff]
    return crc
stored = img[0x127f439:0x127f43d]
print("checksum entry    :", stored.hex(), "-> big-endian value 0x%08x" % struct.unpack('>I', stored)[0])
print("CRC over [0,0x127F439), full 32-bit table  = 0x%08x" % crc32_mpeg2(img[:0x127f439], TABLE))
print("CRC over [0,0x127F439), low-byte-only table = 0x%08x  MATCH=%s" %
      (crc32_mpeg2(img[:0x127f439], [x & 0xff for x in TABLE]), crc32_mpeg2(img[:0x127f439], [x & 0xff for x in TABLE]) == struct.unpack('>I', stored)[0]))
print("Signed range = [0, 0x127F43D): header, all TLVs, every entry header and payload, checksum entry; the signature entry itself is excluded.")
