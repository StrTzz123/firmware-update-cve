#!/usr/bin/env python3
"""B01-09 - build a self-consistent update image signed with a throw-away TEST key.

Usage: python -I forge_test_signature.py <base.image> <out_dir>

This is NOT a bypass.  It reproduces the vendor signing rule so that the vendor
verifier can be driven with (a) a foreign signature under the genuine device keys
(must be rejected) and (b) the same signature in a jail whose key file
/etc/avm_firmware_public_key1 is replaced by the test public key (accepted), which
shows where the trust anchor of the scheme is.

Rule (established with the vendor fwstream, see fwstream_hash_probe.py):
  signed digest = MD5( image with the 512-byte tar block of ./var/signature zeroed )
  signature     = (00 01 FF*91 00 || DigestInfo(MD5) || digest) ** d mod n   (RSA-1024, PKCS#1 v1.5)

Outputs: test_key.pub (device key-file format: modulus hex, exponent hex),
         test_key_priv.txt, sig_forged.bin, <base>.testsigned.image
"""
import hashlib
import os
import random
import sys

DIAG = bytes.fromhex("3020300c06082a864886f70d020505000410")


def is_prime(n, rnd):
    # Miller-Rabin, deterministic-enough for a throw-away key (64 rounds)
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(64):
        a = rnd.randrange(2, n - 2)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def gen_key(seed=0xB0109):
    rnd = random.Random(seed)

    def prime():
        while True:
            c = rnd.getrandbits(512) | (1 << 511) | 1
            for k in range(0, 20000, 2):
                if is_prime(c + k, rnd):
                    return c + k
    while True:
        p, q = prime(), prime()
        if p != q:
            break
    n, phi = p * q, (p - 1) * (q - 1)
    e = 0x10001
    return n, e, pow(e, -1, phi), p, q


def signed_digest(b):
    off = 0
    while off + 512 <= len(b):
        h = b[off:off + 512]
        if h == b"\0" * 512:
            break
        size = int(h[124:136].split(b"\0")[0] or b"0", 8)
        if h[:100].split(b"\0")[0] == b"./var/signature":
            blk = off + 512 + ((size + 511) // 512) * 512
            return hashlib.md5(b[:off] + b"\0" * (blk - off) + b[blk:]).digest(), off + 512, size
        off += 512 + ((size + 511) // 512) * 512
    raise SystemExit("no ./var/signature member")


src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
b = bytearray(open(src, "rb").read())
n, e, d, p, q = gen_key()
digest, data_off, size = signed_digest(b)
k = size - 3 - len(DIAG) - 16
em = b"\x00\x01" + b"\xff" * k + b"\x00" + DIAG + digest
sig = pow(int.from_bytes(em, "big"), d, n).to_bytes(size, "big")
b[data_off:data_off + size] = sig
tag = os.path.basename(src).rsplit(".", 1)[0]
open(os.path.join(out, tag + ".testsigned.image"), "wb").write(b)
open(os.path.join(out, "sig_forged.bin"), "wb").write(sig)
open(os.path.join(out, "test_key.pub"), "w").write("%x\n%06x\n" % (n, e))
open(os.path.join(out, "test_key_priv.txt"), "w").write("n=%x\ne=%x\nd=%x\np=%x\nq=%x\n" % (n, e, d, p, q))
chk = pow(int.from_bytes(sig, "big"), e, n).to_bytes(size, "big")
print("base image        : %s (sha256 %s)" % (os.path.basename(src), hashlib.sha256(b).hexdigest()))
print("signed digest     : %s" % digest.hex())
print("test key          : RSA-%d e=0x%x (throw-away, generated for this test)" % (n.bit_length(), e))
print("PKCS#1 v1.5 round trip ok: %s" % (chk == em))
print("forged signature  : %s..." % sig[:16].hex())
print("wrote %s" % out)
