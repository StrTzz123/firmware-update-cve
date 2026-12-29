import sys, hashlib, binascii
secret = binascii.unhexlify("722104761f554b26aa518027d91de2b0")
for p in sys.argv[1:]:
    d = open(p, "rb").read(); n = len(d)
    h = hashlib.md5(); h.update(secret); h.update(d[:n-20])
    print(p, "size", n, "stored", d[n-20:n-4].hex(), "recomputed", h.hexdigest(), "match", h.digest() == d[n-20:n-4], "magic", d[n-4:].hex(), "byte@0x100", hex(d[0x100]))
