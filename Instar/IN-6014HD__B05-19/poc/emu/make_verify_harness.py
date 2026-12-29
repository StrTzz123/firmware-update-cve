#!/usr/bin/env python3
"""Entry-point stub driver for the vendor token check of INSTAR IN-6014HD ipc_server (B05-19).

ipc_server is stripped and its web server never starts without the camera media SDK, so the vendor
routine that validates an uploaded package is called directly:

    int verify(int expected_type, void *token128)   @ 0x29cfc (file offset 0x21cfc)

A SCRATCH COPY of the binary gets its CRT start-up glue (0xb538..0xb5e4: _start, dtors/ctors stubs,
frame_dummy - code that only __libc_start_main would call) replaced by a 24-byte stub:

    ldr r6, =0x29cfc ; expected routine address
    movw r0, #0x1002 ; expected type: firmware upgrade
    ldr r1, =<token> ; 128-byte token placed right behind the stub literals
    blx r6
    ldr r6, =exit@plt (0xb480)
    bx r6            ; exit(verify(...))  -> shell exit status 0 = accepted, 255 = rejected

No vendor instruction outside 0xb538..0xb5e4 is touched; e_entry stays 0xb538.  The verify routine,
the base64 decoder and every library call are the vendor's own unmodified code.

usage (needs keystone + capstone, e.g. the iotverify conda env):
    make_verify_harness.py <original ipc_server> <outdir> <name>=<token.bin> [...]
"""
import struct
import sys

import capstone
import keystone

BASE = 0x8000        # vaddr = file offset + 0x8000 (first LOAD segment)
ENTRY = 0xB538       # original e_entry (_start)
CRT_END = 0xB5E4     # first byte after the CRT glue that may be overwritten
VERIFY = 0x29CFC
EXIT_PLT = 0xB480
TYPE = 0x1002
STUB = """
    ldr r6, [pc, #16]
    movw r0, #0x1002
    ldr r1, [pc, #12]
    blx r6
    ldr r6, [pc, #8]
    bx r6
"""


def build(orig, token):
    assert len(token) == 128, "token must be the 128 upload tail bytes"
    assert struct.unpack_from("<I", orig, 0x18)[0] == ENTRY, "unexpected e_entry"
    assert struct.unpack_from("<I", orig, 0x1C)[0] == 0x34, "unexpected phdr offset"
    ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    code, _ = ks.asm(STUB, ENTRY)
    code = bytes(code)
    assert len(code) == 24, len(code)
    tok_addr = ENTRY + 24 + 12
    assert tok_addr + 128 <= CRT_END, "stub+token do not fit into the CRT glue"
    patch = code + struct.pack("<III", VERIFY, tok_addr, EXIT_PLT) + token
    off = ENTRY - BASE
    data = bytearray(orig)
    data[off:off + len(patch)] = patch
    # guard: refuse a copy whose entry does not hold the stub
    assert data[0x18:0x1C] == struct.pack("<I", ENTRY)
    assert data[off:off + 4] == code[:4]
    return bytes(data), code, tok_addr


def ranges_identical(a, b, start, end):
    s, e = start - BASE, end - BASE
    return a[s:e] == b[s:e]


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    orig_path, outdir = sys.argv[1], sys.argv[2]
    orig = open(orig_path, "rb").read()
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    for spec in sys.argv[3:]:
        name, tok_path = spec.split("=", 1)
        tok = open(tok_path, "rb").read()
        data, code, tok_addr = build(orig, tok)
        out = "%s/ipc_server.vfy.%s" % (outdir, name)
        with open(out, "wb") as f:           # written only once, after the copy is complete
            f.write(data)
        diff = [i for i in range(len(orig)) if orig[i] != data[i]]
        lo, hi = min(diff), max(diff)
        same = all(ranges_identical(orig, data, s, e) for s, e in ((VERIFY, 0x29DC4), (0xD164, 0xD2A0), (0xB480, 0xB488), (0xB0B4, 0xB0B8)))
        print("== %s  ->  %s" % (spec, out))
        print("   stub @%#x:" % ENTRY)
        for ins in md.disasm(code, ENTRY):
            print("     %08x: %s %s" % (ins.address, ins.mnemonic, ins.op_str))
        print("   token @%#x (128 bytes); bytes changed vs original: %d, file offsets %#x..%#x (allowed %#x..%#x)"
              % (tok_addr, len(diff), lo, hi, ENTRY - BASE, CRT_END - BASE - 1))
        print("   verify@0x29cfc, base64@0xd164, exit@plt, printf@plt byte-identical to original: %s" % same)
        print("   token: len=%d b64=%s" % (struct.unpack_from("<I", tok)[0], tok[4:68].decode()))
