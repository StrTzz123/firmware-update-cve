#!/usr/bin/env python3
"""Attacker step 1: pull the hard-coded TMP private key out of the firmware.

Usage: python3 -I extract_key.py <rootfs>/usr/lib/lua/luci/model/tmp_decrypt.lua OUT.pem

tmp_decrypt.lua is stripped Lua 5.1 bytecode (not plain text).  The PEM is
stored in the constant pool of the main chunk as 27 string constants that the
module concatenates at load time.  This script parses the bytecode with the
same reader as lua51_disasm.py, concatenates constants K12..K38 and writes the
PEM.  It prints the byte offset of every line so the result can be checked
against the raw file (xxd / strings -t x).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lua51_disasm as D  # noqa: E402

BEGIN = b"-----BEGIN RSA PRIVATE KEY-----\n"
END = b"-----END RSA PRIVATE KEY-----\n"


def main():
    src, out = sys.argv[1], sys.argv[2]
    data = open(src, "rb").read()
    if data[:5] != b"\x1bLuaQ":
        sys.exit("not Lua 5.1 bytecode")
    r = D.R(data, "<" if data[6] == 1 else ">")
    r.p = 12
    top = D.load_func(r)
    ks = [(t, off, v) for (t, off, v) in top["k"] if t == 4]
    idx = [i for i, (t, off, v) in enumerate(ks) if v == BEGIN]
    end = [i for i, (t, off, v) in enumerate(ks) if v == END]
    if len(idx) != 1 or len(end) != 1 or end[0] <= idx[0]:
        sys.exit("PEM constants not found")
    pem = b"".join(ks[i][2] for i in range(idx[0], end[0] + 1))
    with open(out, "wb") as f:
        f.write(pem)
    print("source      : %s (%d bytes)" % (src, len(data)))
    print("constants   : K%d..K%d of the main chunk (%d string constants)" % (idx[0], end[0], end[0] - idx[0] + 1))
    for i in range(idx[0], end[0] + 1):
        print("  K%-2d @0x%04x  %s" % (i, ks[i][1], ks[i][2].decode().rstrip("\n")))
    print("wrote %s: %d bytes, %d PEM lines" % (out, len(pem), pem.count(b"\n")))
    # cross-check against the raw file: every PEM line (plus its "\n") must be verbatim in the
    # file at the reported offset; between two lines the file holds the next constant's
    # 5-byte header (type byte 0x04 + 4-byte length), so the lines are not contiguous
    for i in range(idx[0], end[0] + 1):
        line = ks[i][2]
        if data[ks[i][1]:ks[i][1] + len(line)] != line:
            sys.exit("offset mismatch for %r" % line)
    print("cross-check : all %d PEM lines found verbatim in the raw file at 0x%04x..0x%x"
          % (end[0] - idx[0] + 1, ks[idx[0]][1], ks[end[0]][1] + len(ks[end[0]][2])))


if __name__ == "__main__":
    main()
