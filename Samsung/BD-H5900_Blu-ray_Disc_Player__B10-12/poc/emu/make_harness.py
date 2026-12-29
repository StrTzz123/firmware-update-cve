#!/usr/bin/env python3
"""make_harness.py <original bdpprog> <output harness>  (entry-patch driver, B10-12)

Scratch copy of the vendor /usr/local/bin/bdpprog in which exactly two things differ from the original:
  (a) e_entry (file offset 0x18): 0x2e6b0 -> 0x82C97C
  (b) 24 bytes of code + 8 bytes of literals + the path string at 0x82C97C, overwriting the UPG
      version-compare helper (0x82C97C-0x82CA7C, "machine_major_version:%d ..."), which is not
      part of the executed path.
The replacement stub (ARM state) is:

    adr  r0, path              ; "/data/image.ruf"
    ldr  r3, =0x82CE35         ; sub_82CE34  -- the vendor's .RUF MD5 check, Thumb
    blx  r3                    ; ret = sub_82CE34(path): 1 = digest matches, 0 = mismatch,
                               ;                    -2 = CHECKSUM_HEADER/TAIL not found, -1 = open/read error
    and  r0, r0, #0xff         ; process exit status: 1 / 0 / 254 / 255
    ldr  r3, =0x2E184          ; exit@plt
    bx   r3

sub_82CE34 itself (0x82CE34-0x82D008) and everything else stay byte-identical; the script refuses to
write anything if the original does not have the expected entry point / prologue, and prints the
number of differing bytes (must be exactly 4 + 24 + 8 + len(path)).
"""
import struct
import sys

import capstone

TARGET = 0x82CE34          # vendor MD5 check (Thumb)
STUB_VA = 0x82C97C         # version-compare helper, sacrificed for the stub
EXIT_PLT = 0x2E184         # exit@GLIBC_2.4
ORIG_ENTRY = 0x2E6B0
ORIG_PROLOGUE = bytes.fromhex("f0b5051c8bb00e1c")   # push {r4-r7,lr}; adds r5,r0,#0; sub sp,#0x2c; adds r6,r1,#0
PATH = b"/data/image.ruf\0"
LOAD_VA, LOAD_OFF = 0x8000, 0          # first PT_LOAD: vaddr 0x8000 <-> file offset 0

src, dst = sys.argv[1], sys.argv[2]
b = bytearray(open(src, "rb").read())
assert struct.unpack_from("<I", b, 0x18)[0] == ORIG_ENTRY, "unexpected e_entry - not the B10-12 bdpprog?"
so = STUB_VA - LOAD_VA + LOAD_OFF
assert bytes(b[so:so + 8]) == ORIG_PROLOGUE, "unexpected bytes at the stub address"
assert bytes(b[TARGET - LOAD_VA:TARGET - LOAD_VA + 4]) == bytes.fromhex("f0b5e7b0"), "sub_82CE34 prologue?"

stub = b"".join(struct.pack("<I", w) for w in (
    0xE28F0018,            # adr r0, stub+32      (path)
    0xE59F300C,            # ldr r3, [pc, #12]    -> stub+24 = TARGET|1
    0xE12FFF33,            # blx r3
    0xE20000FF,            # and r0, r0, #0xff
    0xE59F3004,            # ldr r3, [pc, #4]     -> stub+28 = exit@plt
    0xE12FFF13,            # bx r3
    TARGET | 1,
    EXIT_PLT,
)) + PATH
b[so:so + len(stub)] = stub
struct.pack_into("<I", b, 0x18, STUB_VA)
assert struct.unpack_from("<I", b, 0x18)[0] == STUB_VA
open(dst, "wb").write(b)

orig = open(src, "rb").read()
diff = [i for i in range(len(orig)) if orig[i] != b[i]]
print(f"stub @ 0x{STUB_VA:x} (file 0x{so:x}), e_entry 0x{ORIG_ENTRY:x} -> 0x{STUB_VA:x}; "
      f"differing bytes: {len(diff)} (entry {sum(0x18 <= i < 0x1C for i in diff)}, stub {sum(i >= so for i in diff)}), "
      f"ranges 0x{min(diff):x}-0x{max(diff):x}")
n_entry = sum(i < 0x1C for i in diff)
assert all(i < 0x1C or so <= i < so + len(stub) for i in diff) and n_entry >= 1, "bytes changed outside e_entry/stub"
assert len(diff) <= n_entry + len(stub), "unexpected number of changed bytes"   # equal bytes inside the stub do not count
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
for ins in md.disasm(bytes(b[so:so + 24]), STUB_VA):
    print(f"  {ins.address:6x}: {ins.bytes.hex()}  {ins.mnemonic} {ins.op_str}")
assert bytes(b[TARGET - LOAD_VA:TARGET - LOAD_VA + 0x1D6]) == orig[TARGET - LOAD_VA:TARGET - LOAD_VA + 0x1D6]
print(f"sub_82CE34..0x82D00A byte-identical to the original: True")
