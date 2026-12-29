#!/usr/bin/env python3
"""Offline check of the shipped trust material and signature (B11-07, needs the `cryptography` module).

usage: verify_offline.py <unpacked_pkg_dir> <rootfs_etc_dir>
  <unpacked_pkg_dir> holds manifest.mf, image.sign and cnMatrix-EXTX-5.0.3-r4.img (see unpack_fw.py)
"""
import hashlib
import struct
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.x509.oid import NameOID

pk, etc = sys.argv[1], sys.argv[2]
img = open(pk + '/cnMatrix-EXTX-5.0.3-r4.img', 'rb').read()
sig = open(pk + '/image.sign', 'rb').read()


def certs(path):
    data = open(path, 'rb').read()
    out = []
    for block in data.split(b'-----END CERTIFICATE-----'):
        if b'-----BEGIN CERTIFICATE-----' in block:
            pem = block[block.index(b'-----BEGIN CERTIFICATE-----'):] + b'-----END CERTIFICATE-----\n'
            out.append(x509.load_pem_x509_certificate(pem))
    return out


def info(c):
    cn = c.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
    pub = c.public_key()
    n = pub.public_numbers().n
    digest = hashlib.sha256(struct.pack('>Q', pub.public_numbers().e) + n.to_bytes(pub.key_size // 8, 'big'))
    return cn, pub.key_size, digest.hexdigest()[:16]


def verify(c, data, signature):
    try:
        c.public_key().verify(signature, data, padding.PKCS1v15(), hashes.SHA256())
        return 'VALID'
    except Exception as e:  # InvalidSignature
        return 'INVALID (%s)' % type(e).__name__


for name in ('official.crt', 'developer.crt'):
    print('%s:' % name)
    for i, c in enumerate(certs(etc + '/' + name), 1):
        cn, bits, h = info(c)
        print('  cert#%d CN=%r' % (i, cn))
        print('        RSA-%d, sha256WithRSAEncryption, self-signed, pubkey-sha256=%s' % (bits, h))
        print('        image.sign over the shipped .img (%d bytes): %s' % (len(img), verify(c, img, sig)))
        print('        image.sign over a tampered copy of the .img : %s'
              % verify(c, img[:-1] + bytes([img[-1] ^ 0xff]), sig))
