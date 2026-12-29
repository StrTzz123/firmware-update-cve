#!/usr/bin/env python3
"""Pack a directory into a newc cpio initramfs (root-owned, sorted), adding /dev/console and /dev/null.
Standard library only. Usage: python3 -I pack_cpio.py <dir> <out.cpio>
"""
import os
import stat
import sys


def hdr(name, ino, mode, uid, gid, nlink, mtime, size, devmajor=0, devminor=0, rmajor=0, rminor=0):
    fields = [ino, mode, uid, gid, nlink, mtime, size, 0, 0, rmajor, rminor, len(name) + 1, 0]  # namesize counts the NUL
    return (b"070701" + b"".join(b"%08X" % (f & 0xFFFFFFFF) for f in fields) + name + b"\0")


def pad(b):
    return b + b"\0" * ((4 - len(b) % 4) % 4)


def walk(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        names = sorted(dirnames) + sorted(filenames)
        for n in names:
            p = os.path.join(dirpath, n)
            rel = "." + p[len(root):]
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                data = os.readlink(p).encode()
                mode = 0o120777
            elif stat.S_ISDIR(st.st_mode):
                data = b""
                mode = 0o040755
            elif stat.S_ISREG(st.st_mode):
                with open(p, "rb") as f:
                    data = f.read()
                mode = 0o100000 | (st.st_mode & 0o7777)      # S_IFREG must be set or the kernel drops the file
            else:
                continue                                     # no device nodes in the tree; added below
            out.append((rel, mode, st.st_mtime, data))
    return out


def main():
    root, out = sys.argv[1], sys.argv[2]
    entries = walk(root)
    entries.append(("dev/console", 0o020600, 0, b""))
    entries.append(("dev/null", 0o020666, 0, b""))
    blob = b""
    for i, (name, mode, mtime, data) in enumerate(entries, 1):
        rmaj, rmin = (5, 1) if name == "dev/console" else ((1, 3) if name == "dev/null" else (0, 0))
        # header + NUL-terminated name is padded to 4, then the data is padded to 4
        blob += pad(hdr(name.encode(), i, mode, 0, 0, 1, int(mtime), len(data), 0, 0, rmaj, rmin)) + pad(data)
    blob += pad(hdr(b"TRAILER!!!", 0, 0, 0, 0, 1, 0, 0))
    with open(out, "wb") as f:
        f.write(blob)
    print("pack_cpio: %d entries, %d bytes -> %s" % (len(entries), len(blob), out))


if __name__ == "__main__":
    main()
