#!/usr/bin/env python3
"""Offline reproduction of the KN-1012 firmware signature check (static analysis only).

Usage: python3 verify_trailer_gap.py <firmware.bin>

Model taken from lib/libndmBase.so (ndm_fw_dump_ @0x132ca0, ndm_fw_dump @0x1345b0):
  * image body  = file[0 : file_size - 60]            (TrailerSize() == 60)
  * body is hashed in block_size (TLV tag 0x00010005 = 0x20000) blocks;
  * the block holding the TLV.NDM. segment is rebuilt before hashing:
        blob[0:8] || 4 zero bytes (segment CRC field) || blob[12:0x1180] || 0xFF padding
    with the signature TLV value (tag 0x00010004, 76 bytes) zeroed in place;
  * EVP_DigestVerifyFinal(ctx, DER signature, 71) with the leaf certificate key
    (ECDSA, SHA-256, secp256k1 with explicit ECParameters).
Everything is implemented with the Python standard library; nothing is executed from the image.
"""
import base64, hashlib, struct, sys, zlib

BS = 0x20000
BLOB_LEN = 0x1180

def parse(b, i=0):
    t = b[i]; i += 1
    l = b[i]; i += 1
    if l & 0x80:
        k = l & 0x7f; l = int.from_bytes(b[i:i+k], 'big'); i += k
    if t in (0x30, 0x31):
        out = []; end = i + l
        while i < end:
            v, i = parse(b, i); out.append(v)
        return out, i
    return (t, b[i:i+l]), i + l

def as_int(v): return int.from_bytes(v, 'big')

def ec_add(P, Q, p, a):
    if P is None: return Q
    if Q is None: return P
    if P[0] == Q[0] and (P[1] + Q[1]) % p == 0: return None
    if P == Q: l = (3 * P[0] * P[0] + a) * pow(2 * P[1], -1, p) % p
    else: l = (Q[1] - P[1]) * pow(Q[0] - P[0], -1, p) % p
    x = (l * l - P[0] - Q[0]) % p
    return (x, (l * (P[0] - x) - P[1]) % p)

def ec_mul(k, P, p, a):
    R = None
    while k:
        if k & 1: R = ec_add(R, P, p, a)
        P = ec_add(P, P, p, a); k >>= 1
    return R

def ecdsa_verify(C, digest, r, s):
    p, a, n = C['p'], C['a'], C['n']
    z = int.from_bytes(digest, 'big')
    if z.bit_length() > n.bit_length(): z >>= (z.bit_length() - n.bit_length())
    w = pow(s, -1, n)
    R = ec_add(ec_mul(z * w % n, C['G'], p, a), ec_mul(r * w % n, C['Q'], p, a), p, a)
    return R is not None and R[0] % n == r

def main(path):
    d = open(path, 'rb').read()
    n = len(d)
    body = n - 60
    print("firmware            : %s (%d bytes, sha256 %s)" % (path.rsplit('/', 1)[-1], n, hashlib.sha256(d).hexdigest()))
    print("image body          : [0, %#x) = %d blocks of %#x" % (body, body // BS, BS))
    off = d.find(b"TLV.NDM.")
    blob = d[off:off+BLOB_LEN]
    ents = {}; pos = 16
    while pos + 8 <= len(blob):
        tag, ln = struct.unpack(">II", blob[pos:pos+8])
        ents[tag] = (pos + 8, ln, blob[pos+8:pos+8+ln])
        pos = (pos + 8 + ln + 7) & ~7
    sig_off, sig_len, sig_val = ents[0x00010004]
    der = sig_val[4:4 + struct.unpack(">I", sig_val[:4])[0]]
    print("TLV.NDM. segment    : @%#x, %#x bytes; signature tag 0x00010004 value @%#x len %d (DER %d)" % (off, BLOB_LEN, off + sig_off, sig_len, len(der)))
    certs = ents[0x00010002][2]
    blocks = []; p = 0
    while True:
        j = certs.find(b"-----BEGIN CERTIFICATE-----", p)
        if j < 0: break
        k = certs.find(b"-----END CERTIFICATE-----", j)
        blocks.append(base64.b64decode(b"".join(certs[j+27:k].split()))); p = k
    cert, _ = parse(blocks[0])
    tbs = cert[0]
    fields = tbs[1:] if isinstance(tbs[0], tuple) and tbs[0][0] == 0xa0 else tbs
    spki = fields[5]
    ep = spki[0][1]
    point = spki[1][1][1:]
    C = dict(p=as_int(ep[1][1][1]), a=as_int(ep[2][0][1]), b=as_int(ep[2][1][1]), n=as_int(ep[4][1]),
             G=(as_int(ep[3][1][1:33]), as_int(ep[3][1][33:65])), Q=(as_int(point[1:33]), as_int(point[33:65])))
    curve = "secp256k1" if C['p'] == 2**256 - 2**32 - 977 else ("NIST P-256" if C['p'] == 2**256 - 2**224 + 2**192 + 2**96 - 1 else "unknown")
    try:
        from cryptography import x509
        xc = x509.load_der_x509_certificate(blocks[0])
        who = "%s, %s .. %s" % (xc.subject.rfc4514_string(), xc.not_valid_before_utc.date(), xc.not_valid_after_utc.date())
    except Exception:
        who = "first certificate of TLV tag 0x00010002"
    print("signing key         : %s" % who)
    print("                      ECDSA over SHA-256, curve %s (explicit ECParameters in the certificate)" % curve)
    sg, _ = parse(der)
    r, s = as_int(sg[0][1]), as_int(sg[1][1])

    def signed_digest(data):
        h = hashlib.sha256()
        hole = off // BS
        for i in range(body // BS):
            blk = bytearray(data[i*BS:(i+1)*BS])
            if i == hole:
                blk[sig_off:sig_off+sig_len] = b"\x00" * sig_len
                blk[8:12] = b"\x00" * 4
                blk[BLOB_LEN:BS] = b"\xff" * (BS - BLOB_LEN)
            h.update(blk)
        return h.digest()

    dg = signed_digest(d)
    print("SHA-256(signed data): %s" % dg.hex())
    print("ECDSA verify        : %s" % ("VALID" if ecdsa_verify(C, dg, r, s) else "INVALID"))

    def trailer_checks(t):
        magic, fwid = t[:4], struct.unpack("<I", t[4:8])[0]
        ident = t[8:56].split(b"\x00", 1)[0].decode("ascii", "replace")
        crc = struct.unpack("<I", t[56:60])[0]
        ok = (magic == b"ZNBG" and fwid not in (0, 0xfffffffe, 0xffffffff) and len(ident) > 0
              and crc == (zlib.crc32(d[:body]) ^ 0xffffffff) and fwid == 0x00801012)
        return ident, fwid, crc, ok

    t = d[body:]
    ident, fwid, crc, ok = trailer_checks(t)
    print("trailer @%#x       : magic %r fw-id %#010x id %r crc %#010x" % (body, t[:4].decode(), fwid, ident, crc))
    print("  ndm checks (magic, fw-id == 0x00801012, id non-empty, crc == ~crc32(body)): %s" % ("PASS" if ok else "FAIL"))
    t2 = bytearray(t)
    fake = b"KN-1012 9.99.C.9.9-9"
    t2[8:8+len(fake)] = fake
    d2 = d[:body] + bytes(t2)
    ident2, fwid2, crc2, ok2 = trailer_checks(bytes(t2))
    dg2 = signed_digest(d2)
    print("tampered trailer    : id %r (fw-id and CRC field left unchanged)" % ident2)
    print("  ndm checks        : %s" % ("PASS" if ok2 else "FAIL"))
    print("  SHA-256(signed)   : %s (%s)" % (dg2.hex(), "unchanged" if dg2 == dg else "CHANGED"))
    print("  ECDSA verify      : %s   <== trailer bytes are outside the signature" % ("VALID" if ecdsa_verify(C, dg2, r, s) else "INVALID"))

if __name__ == "__main__":
    main(sys.argv[1])
