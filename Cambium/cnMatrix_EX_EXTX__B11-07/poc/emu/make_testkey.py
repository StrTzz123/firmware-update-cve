#!/usr/bin/env python3
"""Stand-in for the (not shipped) private key of the shipped "cnMatrix Developer Image Signing
Certificate" (B11-07 emulation).

The developer private key is not in the firmware, so to show what the vendor verifier does once
/etc/image.crt carries two certificates we generate a throw-away RSA-4096 test key and a
self-signed certificate with the same subject DN as the shipped developer certificate, build a
trust-anchor bundle [official.crt + test cert], and sign a tampered copy of the firmware image
(last byte of the .img flipped) the way image.sign is laid out: raw 512-byte PKCS#1 v1.5
signature over SHA-256 of the whole image file.

usage: make_testkey.py <out_dir> <official.crt> <image.img>
  -> test_key.pem, test_cert.pem, bundle_official+test.pem, image_tampered.img,
     image_tampered.sign (test key), image_untampered.sign (test key, over the original image)
"""
import datetime
import hashlib
import os
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

out, official, image = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
key = rsa.generate_private_key(public_exponent=65537, key_size=4096)
name = x509.Name([
    x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
    x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "California"),
    x509.NameAttribute(NameOID.LOCALITY_NAME, "San Jose"),
    x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Cambium Networks"),
    x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "Engineering15"),
    x509.NameAttribute(NameOID.COMMON_NAME, "cnMatrix Developer Image Signing Certificate"),
])
cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(datetime.datetime(2026, 1, 1))
        .not_valid_after(datetime.datetime(2027, 1, 1))
        .sign(key, hashes.SHA256()))


def sign(data):
    return key.sign(data, padding.PKCS1v15(), hashes.SHA256())


img = open(image, "rb").read()
tampered = img[:-1] + bytes([img[-1] ^ 0xFF])
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
open(os.path.join(out, "test_key.pem"), "wb").write(
    key.private_bytes(Encoding.PEM, PrivateFormat.TraditionalOpenSSL, NoEncryption()))
open(os.path.join(out, "test_cert.pem"), "wb").write(cert.public_bytes(Encoding.PEM))
open(os.path.join(out, "bundle_official+test.pem"), "wb").write(open(official, "rb").read() + cert.public_bytes(Encoding.PEM))
open(os.path.join(out, "image_tampered.img"), "wb").write(tampered)
open(os.path.join(out, "image_tampered.sign"), "wb").write(sign(tampered))
open(os.path.join(out, "image_untampered.sign"), "wb").write(sign(img))
print("test key: RSA-4096, self-signed CN=%r" % cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value)
print("original  image sha256=%s size=%d" % (hashlib.sha256(img).hexdigest(), len(img)))
print("tampered  image sha256=%s size=%d (last byte 0x%02x -> 0x%02x)"
      % (hashlib.sha256(tampered).hexdigest(), len(tampered), img[-1], tampered[-1]))
print("signatures (test key, PKCS#1 v1.5 / SHA-256): %d bytes each" % len(sign(tampered)))
