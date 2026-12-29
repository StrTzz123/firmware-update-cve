#!/usr/bin/env python3
"""List the entries of an FPKG package: name, entry type, length, sha256 of the payload."""
import sys, struct, hashlib
d = open(sys.argv[1], 'rb').read()
assert d[:4] == b'FPKG'
p = struct.unpack('>I', d[8:12])[0]
while p + 28 <= len(d):
    etype = struct.unpack('<I', d[p + 5:p + 9])[0]
    ln = int.from_bytes(d[p + 9:p + 12], 'big')
    name = d[p + 12:p + 28].rstrip(b'\0').decode('latin1')
    data = d[p + 28:p + 28 + ln]
    print("%-14s type=%d %8d %s" % (name, etype, ln, hashlib.sha256(data).hexdigest()))
    p += 28 + ln
