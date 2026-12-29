#!/usr/bin/env python3
"""Reproduce, offline and read-only, the Ed25519 package-signature check of the
RouterOS installer (/nova/bin/installer).

usage: verify_signature.py <firmware.npk> <rootfs/nova/bin/installer>

What the binary does (virtual addresses of the ARM32 installer):
  0x16924  TLV type 0x19 switches the stream hash object to SHA-256
  0x1b9ac  at TLV type 9: digest -> 32 bytes at stream+0x194
  0x1bad0  pubkey blob = [0x3125c, 0x3125c+32)   (.data, file offset 0x1125c)
  0x1bb18  eddsa::verify(pubkey, msg, sig) with sig = bytes +0x44..+0x84 of the TLV payload
  0x1bb1c  non-zero return = accept; otherwise "broken package" (0x1b9f0)
This script locates the type-1 and type-9 TLVs in the NPK, hashes the byte range
between them and checks the signature with the key read from the binary.
"""
import hashlib, struct, sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

npk = open(sys.argv[1], "rb").read()
ins = open(sys.argv[2], "rb").read()
if struct.unpack_from("<I", npk, 0)[0] != 0xBAD0F11E:
    raise SystemExit("not an NPK file")

tlvs, off = [], 8
while off + 6 <= len(npk):
    t, size = struct.unpack_from("<HI", npk, off)
    tlvs.append((off, t, npk[off + 6: off + 6 + size]))
    off += 6 + size
by_type = {t: (o, p) for o, t, p in tlvs}
name_off = by_type[1][0]
sig_off, sigblk = by_type[9]
squash_off = by_type[0x15][0]
msg_end = sig_off + 6                      # includes the 6-byte type-9 TLV header

pub = ins[0x1125c: 0x1125c + 32]
sig = sigblk[0x44: 0x84]
print("public key (installer .data 0x3125c): %s" % pub.hex())
print("signed range: NPK[0x%X:0x%X] = %d bytes" % (name_off, msg_end, msg_end - name_off))
print("  (name block, every TLV header, squashfs @0x%X, boot image, up to the signature TLV header)"
      % squash_off)
print("signature = type-9 payload bytes +0x44..+0x84:")
print("  +0x44: %s" % sig[:32].hex())
print("  +0x64: %s" % sig[32:].hex())
msg = hashlib.sha256(npk[name_off:msg_end]).digest()
print("SHA-256 of signed range: %s" % msg.hex())

def check(message, signature):
    try:
        Ed25519PublicKey.from_public_bytes(pub).verify(signature, message)
        return True
    except Exception:
        return False

print("TEST 1 original package                         : %s" % ("ACCEPTED" if check(msg, sig) else "REJECTED"))
# control: one flipped byte inside the squashfs payload
tampered = bytearray(npk)
tampered[squash_off + 6 + 4096] ^= 0x01
tmsg = hashlib.sha256(bytes(tampered[name_off:msg_end])).digest()
print("TEST 2 control, 1 byte flipped in squashfs      : %s"
      % ("ACCEPTED" if check(tmsg, sig) else "REJECTED"))
# control: trailing byte after the signature TLV (not covered by the signature)
tail = bytearray(npk)
tail[sig_off + 6 + 0x84] ^= 0x01
print("TEST 3 control, 1 byte flipped after signature  : %s"
      % ("ACCEPTED" if check(hashlib.sha256(bytes(tail[name_off:msg_end])).digest(), sig) else "REJECTED"))
# which start offset is signed?
for start, label in ((0, "file start"), (8, "after 8-byte header"), (0x14, "after name TLV header")):
    m = hashlib.sha256(npk[start:msg_end]).digest()
    print("      start 0x%02X (%-22s): %s" % (start, label, "ACCEPTED" if check(m, sig) else "rejected"))
