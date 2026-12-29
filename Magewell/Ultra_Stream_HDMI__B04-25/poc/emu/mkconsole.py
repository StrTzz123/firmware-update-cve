"""Write a newc cpio archive holding only a /dev/console character node (5,1).

The node is created inside the guest by the kernel when it unpacks the initramfs;
nothing is created on the host.

Usage: python -I mkconsole.py <out.cpio>
"""
import sys
from pathlib import Path


def entry(path, ino, mode=0, major=0, minor=0):
    name = path.encode() + b"\0"
    fields = [ino, mode, 0, 0, 1, 0, 0, 0, 0, major, minor, len(name), 0]
    data = b"070701" + b"".join(b"%08x" % x for x in fields) + name
    return data + b"\0" * (-len(data) % 4)


data = entry("dev/console", 1, 0o020600, 5, 1) + entry("TRAILER!!!", 2)
data += b"\0" * (-len(data) % 512)
Path(sys.argv[1]).write_bytes(data)
print("console.cpio:", len(data), "bytes")
