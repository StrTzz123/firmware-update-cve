#!/usr/bin/env python3
"""Make a scratch copy of the vendor /bin/netflash that loads the MTD fake (mf.so).

NOT a code patch: the only bytes changed are 10 bytes of the dynamic string table.
The uClibc loader resolves symbols through the dependencies in breadth-first order,
so the shim has to be searched before libc; it takes the place of libdl.so.0, which
netflash does not use (it imports no dlopen/dlsym symbol) and which mf.so pulls in
again as its own dependency:

  .dynstr "libdl.so.0\\0"  ->  "/mnt/mf.so\\0"     (same length, in place)

usage: patch_netflash_jail.py SRC(netflash) DST
"""
import hashlib
import sys


def main():
    src, dst = sys.argv[1], sys.argv[2]
    d = bytearray(open(src, "rb").read())
    assert d[:4] == b"\x7fELF" and d[4] == 1 and d[5] == 1, "ELF32 LE expected"
    old, new = b"libdl.so.0\0", b"/mnt/mf.so\0"
    assert len(old) == len(new) and d.count(old) == 1, d.count(old)
    off = d.find(old)
    d[off:off + len(old)] = new
    open(dst, "wb").write(d)
    orig = open(src, "rb").read()
    diff = [k for k in range(len(d)) if d[k] != orig[k]]
    print("patched copy %s (sha256 %s)" % (dst, hashlib.sha256(d).hexdigest()))
    print("  %d bytes differ from the vendor file (vendor sha256 %s): .dynstr 0x%x-0x%x %r -> %r"
          % (len(diff), hashlib.sha256(orig).hexdigest(), off, off + len(old) - 1, old, new))


if __name__ == "__main__":
    main()
