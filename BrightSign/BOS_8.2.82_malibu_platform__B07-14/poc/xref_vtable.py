#!/usr/bin/env python3
"""xref_vtable.py <check-for-update>  -- resolve the exceptions thrown by the .bsfw verification routine.

The routine at 0x4287f0 is stripped, so its own name is unknown.  The vtable pointers it stores into
the exception objects identify the classes it throws through their typeinfo; together with the
message strings this is what the class names in the report rest on.
"""
import os
import struct
import sys

sys.dont_write_bytecode = True               # keep poc/ free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bsfw  # noqa: E402

THROWS = (  # (label, vtable address point stored into the exception, message string VA)
    ("digest differs,   throw @0x4288e8", 0x44dbc0, 0x448480),
    ("no valid signature, throw @0x428a50", 0x44dbe8, 0x4484e0),
)


def main(argv):
    elf = open(argv[1], "rb").read()

    def u64(va):
        return struct.unpack_from("<Q", elf, bsfw.elf_va_to_off(elf, va))[0]

    def cstr(va):
        off = bsfw.elf_va_to_off(elf, va)
        return elf[off:elf.index(b"\0", off)].decode("ascii", "replace")

    for label, vptr, msg in THROWS:
        ti = u64(vptr - 8)                   # GCC vtable: [offset_to_top][typeinfo][virtual fns...]
        print("%-36s vptr 0x%x -> typeinfo 0x%x -> %s ; message %r" % (label, vptr, ti, cstr(u64(ti + 8)), cstr(msg)))


if __name__ == "__main__":
    main(sys.argv)
