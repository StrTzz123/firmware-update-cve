#!/usr/bin/env python3
"""Build a DVFW firmware container - the format accepted by Speco IP Intercom `fwupgrade`
(and by the HTTP upload handlers, which only check the 4-byte mark).

usage: build_dvfw.py <payload_file> <out_file> [apps|kernel|data]

Layout (all integers big-endian), 60-byte header + payload:
  0x00  4  mark "DVFW"                    (checked by memcmp in intercom and by fwupgrade)
  0x04  4  magic 0x55bb67bd
  0x08  4  node_count = 1
  0x0c 48  node:
        +0x00 4  1
        +0x04 4  payload offset (0x3c)
        +0x08 4  partition size field (apps 0x400000, kernel 0x80000, data 0x380000)
        +0x0c 4  payload length
        +0x10 16 name, NUL padded ("apps" -> /dev/mtdblock6)
        +0x20 16 MD5(payload)  <-- the ONLY integrity check; computed here from the payload
"""
import hashlib
import struct
import sys

PART = {"apps": 0x00400000, "kernel": 0x00080000, "data": 0x00380000}


def build(payload: bytes, name: str = "apps") -> bytes:
    node = (struct.pack(">IIII", 1, 60, PART[name], len(payload))
            + name.encode().ljust(16, b"\0")
            + hashlib.md5(payload).digest())
    assert len(node) == 48
    return b"DVFW" + struct.pack(">II", 0x55BB67BD, 1) + node + payload


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or (len(sys.argv) == 4 and sys.argv[3] not in PART):
        sys.exit(__doc__)
    data = open(sys.argv[1], "rb").read()
    out = build(data, sys.argv[3] if len(sys.argv) == 4 else "apps")
    open(sys.argv[2], "wb").write(out)
    print("wrote %s: %d bytes (payload %d, md5 %s)"
          % (sys.argv[2], len(out), len(data), hashlib.md5(data).hexdigest()))
