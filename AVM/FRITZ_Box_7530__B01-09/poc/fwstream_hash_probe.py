#!/usr/bin/env python3
"""B01-09 - differential probe of what the vendor `fwstream` feeds into its MD5.

Usage: python -I fwstream_hash_probe.py <original.image> <rootfs_dir> <scratch_dir> <out.txt>

For each variant of the update image (one controlled change per variant) the
unmodified vendor /usr/bin/fwstream is run under qemu-arm and its stderr result
line is recorded.  Shows which bytes of the tar influence `sigcrc=`.  The
scratch copies are deleted again.
"""
import hashlib
import os
import subprocess
import sys

fw, rootfs, scratch, outp = sys.argv[1:5]
os.makedirs(scratch, exist_ok=True)
orig = open(fw, "rb").read()


def members(b):
    res, off = [], 0
    while off + 512 <= len(b):
        hdr = b[off:off + 512]
        if hdr == b"\0" * 512:
            break
        name = hdr[:100].split(b"\0")[0].decode()
        size = int(hdr[124:136].split(b"\0")[0].strip() or b"0", 8)
        res.append((name, off, off + 512, size))
        off += 512 + ((size + 511) // 512) * 512
    return res, off


M, end_of_members = members(orig)
idx = {n: (h, d, s) for n, h, d, s in M}


def fixsum(b, h):
    b[h + 148:h + 156] = b" " * 8
    b[h + 148:h + 156] = ("%06o\0 " % (sum(b[h:h + 512]) & 0o7777777)).encode()
    return b


def mod_header(name, field, new):
    h, d, s = idx[name]
    b = bytearray(orig)
    old = bytes(b[h + field[0]:h + field[1]])
    b[h + field[0]:h + field[1]] = new
    return fixsum(b, h), old


def flip_at(pos):
    b = bytearray(orig)
    b[pos] ^= 1
    return b, bytes(orig[pos:pos + 1])


def zero_trailer():
    b = bytearray(orig)
    b[-1] = 1  # last byte of the trailing zero-block padding
    return b, b"\0"


cases = []
cases.append(("ORIGINAL (unmodified vendor image)", bytearray(orig), None))
for name, field, label, new in [
    ("./var/content", (136, 148), "mtime of ./var/content header", b"17000000000\0"),
    ("./var/content", (108, 116), "uid of ./var/content header", b"0001750\0"),
    ("./var/content", (116, 124), "gid of ./var/content header", b"0001750\0"),
    ("./var/content", (100, 108), "mode of ./var/content header", b"0000700\0"),
    ("./var/content", (265, 297), "uname of ./var/content header", b"nobody\0" + b"\0" * 25),
    ("./var/content", (345, 500), "prefix field of ./var/content header", b"x\0" + b"\0" * 153),
]:
    b, old = mod_header(name, field, new)
    cases.append(("tar header field changed (checksum fixed): %s" % label, b, old))
h, d, s = idx["./var/content"]
cases.append(("padding byte after ./var/content data (offset 0x%x)" % (d + s), *flip_at(d + s)))
cases.append(("one byte inside ./var/signature member (offset 0x%x)" % idx["./var/signature"][1], *flip_at(idx["./var/signature"][1])))
cases.append(("one byte inside ./var/install member", *flip_at(idx["./var/install"][1] + 0x400)))
cases.append(("one byte inside ./var/tmp/filesystem.image", *flip_at(idx["./var/tmp/filesystem.image"][1] + 0x100000)))
cases.append(("one byte inside ./var/tmp/kernel.image", *flip_at(idx["./var/tmp/kernel.image"][1] + 0x8000)))
cases.append(("last byte of file (trailing zero padding)", *zero_trailer()))
cases.append(("header block of ./var/content: unchanged bytes, checksum re-encoded identically (control)",
              fixsum(bytearray(orig), h), None))

lines = ["$ qemu-arm -L <rootfs> <rootfs>/usr/bin/fwstream 0 0 1048576 /dev/null < <variant>   # stderr result line",
         "fwstream sha256 %s" % hashlib.sha256(open(os.path.realpath(os.path.join(rootfs, "usr/bin/fwstream")), "rb").read()).hexdigest(),
         ""]
for label, b, old in cases:
    p = os.path.join(scratch, "probe.image")
    with open(p, "wb") as f:
        f.write(b)
    r = subprocess.run(["qemu-arm", "-L", rootfs, os.path.join(rootfs, "usr/bin/fwstream"), "0", "0", "1048576", "/dev/null"],
                       stdin=open(p, "rb"), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600)
    res = r.stderr.decode("latin1").strip().splitlines()
    res = [l for l in res if l.startswith("total=")]
    sig = res[0].split("sigcrc=")[1] if res else "?"
    lines.append("%-78s -> %s" % (label, res[0] if res else "(no result line)"))
    lines.append("%-78s    %s" % ("", "SAME digest as original" if sig == "540cda0fae5791801857aaf84fbc86ee" else "digest CHANGED"))
os.remove(p)
with open(outp, "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
