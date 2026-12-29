#!/usr/bin/env python3
"""B11-01 -- stdlib-only parser for the Ruijie RGOS upgrade package (RPM v3).

    python3 -I rpm_parse.py <install.bin> [--dump-tag ID]

Prints every tag of the signature header and of the main header, recomputes the
header SHA-1 (RPMSIGTAG_SHA1HEADER) and the payload MD5 (RPMSIGTAG_MD5), and
says which cryptographic signature tags are present.
"""
import gzip, hashlib, struct, sys

TYPES = {0: "NULL", 1: "CHAR", 2: "INT8", 3: "INT16", 4: "INT32", 5: "INT64",
         6: "STRING", 7: "BIN", 8: "STRING_ARRAY", 9: "I18NSTRING"}
SIGTAGS = {1000: "RPMSIGTAG_SIZE", 1002: "RPMSIGTAG_PGP", 1003: "RPMSIGTAG_MD5",
           1004: "RPMSIGTAG_MD5(rpm>=4.6: payload digest)", 266: "RPMSIGTAG_LEMD5",
           267: "RPMSIGTAG_RSA", 268: "RPMSIGTAG_DSA", 269: "RPMSIGTAG_SHA1",
           270: "RPMSIGTAG_PGP", 271: "RPMSIGTAG_GPG", 273: "RPMSIGTAG_PUBKEYS",
           508: "RPMSIGTAG_PAYLOADSHA256", 509: "RPMSIGTAG_OPENPGP", 510: "RPMSIGTAG_SHA256"}
CRYPTO_SIG_TAGS = {267, 268, 270, 271, 273, 509}

def read_header(blob, off):
    magic, nindex, hsize = struct.unpack(">8sII", blob[off:off + 16])
    assert magic[:4] == b"\x8e\xad\xe8\x01", magic
    store = off + 16 + 16 * nindex
    tags = []
    for i in range(nindex):
        tag, typ, toff, cnt = struct.unpack(">IIiI", blob[off + 16 + 16 * i: off + 32 + 16 * i])
        raw = blob[store + toff:]
        if typ == 0: val = None
        elif typ in (2, 3, 4, 5):
            n = {2: 1, 3: 2, 4: 4, 5: 8}[typ]
            val = list(struct.unpack(">%d%s" % (cnt, {2: "B", 3: "H", 4: "I", 5: "Q"}[typ]), raw[:n * cnt]))
        elif typ == 6: val = raw[:raw.index(b"\0")].decode("latin1")
        elif typ == 7: val = raw[:cnt]
        elif typ in (8, 9): val = raw[:raw.index(b"\0\0")].decode("latin1").split("\0")
        else: val = raw[:cnt]
        tags.append((tag, typ, cnt, toff, val))
    end = store + hsize
    return tags, end, blob[off:end]

def main():
    path = sys.argv[1]
    blob = open(path, "rb").read()
    magic, major, minor, ptype, archnum = struct.unpack(">4sBBHH", blob[:10])
    name = blob[10:76].rstrip(b"\0").decode("latin1")
    print("file      : %s (%d bytes)" % (path, len(blob)))
    print("lead      : magic=%s rpm %d.%d type=%d arch=%d name=%r" % (magic.hex(), major, minor, ptype, archnum, name))
    sig, end, _ = read_header(blob, 96)
    sig_end_padded = (end + 7) & ~7
    print("\nsignature header @0x60: %d index entries, ends at 0x%x" % (len(sig), end))
    for tag, typ, cnt, toff, val in sig:
        shown = val.hex() if typ == 7 else (repr(val)[:110])
        print("  tag %-5d %-34s type=%-11s count=%-4d off=%-4d %s" % (tag, SIGTAGS.get(tag, ""), TYPES.get(typ), cnt, toff, shown))
    present = sorted(t for t, *_ in sig if t in CRYPTO_SIG_TAGS)
    print("  >> cryptographic signature tags present (267 RSA/268 DSA/270 PGP/271 GPG/273 PUBKEYS/509 OPENPGP): %s" % (present or "NONE"))
    hdr, hend, hblob = read_header(blob, sig_end_padded)
    print("\nmain header @0x%x: %d index entries, ends at 0x%x (%d bytes)" % (sig_end_padded, len(hdr), hend, len(hblob)))
    for tag, typ, cnt, toff, val in hdr:
        shown = (val.hex() if typ == 7 else repr(val))
        if len(shown) > 120: shown = shown[:120] + "...(%d chars)" % len(shown)
        print("  tag %-5d type=%-11s count=%-4d off=%-4d %s" % (tag, TYPES.get(typ), cnt, toff, shown))
    st = {t: v for t, _, _, _, v in sig}
    # header SHA-1
    sha1 = hashlib.sha1(hblob).hexdigest()
    print("\nRPMSIGTAG_SHA1HEADER (269) : %s" % st.get(269))
    print("recomputed SHA-1 of main    : %s  -> %s" % (sha1, "MATCH" if sha1 == st.get(269) else "MISMATCH"))
    payload = blob[hend:]
    md5 = hashlib.md5(payload).hexdigest()
    print("RPMSIGTAG_MD5 (1004)        : %s" % st[1004].hex())
    print("recomputed MD5 of payload   : %s  -> %s" % (md5, "MATCH" if md5 == st[1004].hex() else "MISMATCH"))
    raw = gzip.decompress(payload)
    print("payload @0x%x: %d bytes (gzip), %d bytes decompressed; RPMSIGTAG_PAYLOADSIZE (1007) = %d -> %s"
          % (hend, len(payload), len(raw), st[1007][0], "MATCH" if st[1007][0] == len(raw) else "MISMATCH"))
    if "--dump-tag" in sys.argv[1:]:
        t = int(sys.argv[sys.argv[1:].index("--dump-tag") + 2])
        for tag, typ, cnt, toff, val in hdr:
            if tag == t:
                print("\n--- main header tag %d ---\n%s" % (t, "\n".join(val) if isinstance(val, list) else (val if isinstance(val, str) else val.decode("latin1"))))

if __name__ == "__main__":
    main()
