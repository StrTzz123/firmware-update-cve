#!/usr/bin/env python3
"""B15-26: entry-patch driver for the vendor ROM gate in /usr/bin/voip (ARMv7, stripped).

  python make_harness.py <rootfs> <out_dir>

Copies usr/bin/voip to <out_dir>/voip_harness and redirects the ELF entry point to a
small ARM stub that calls the firmware's own

    int UpgradeImpl_CheckRomFile(const char *romPath, void *headOut)   @ voip+0x18de64

with argv[1], prints "UpgradeImpl_CheckRomFile ret=0x........" and exits 0 when the
vendor code accepted the file (anything else on rejection).

The gate itself (UpgradeImpl_CheckRomFile, hl_common_file_check,
hl_common_file_calcAddValue, the MD5 code, stat/fopen/fread) is byte-identical to the
firmware.  The copy differs from the original only in:
  1. ELF header e_entry (file offset 0x18)
  2. the last 0x100 bytes of .ARM.exidx (unwind index, unused on this path) = two stubs
  3. two instructions in the vendor log output routine (voip+0x4c0224): its sink call
       0x4c0374  mov r0, #1        -> mov r0, r5        (formatted message)
       0x4c0378  bl  0x4bfc94      -> bl  stub_sink     (write(2, msg, strlen))
     so the vendor's own log lines ("File Digest check OK", ...) become visible.  The
     stock sink needs the vendor log service, which is not running under qemu-user.
Every changed byte is listed in <out_dir>/harness_diff.txt.
"""
import struct
import sys
from pathlib import Path

import capstone
import keystone

CHECK_ROM_FILE = 0x18DE64
BASE = 0x10000                      # vaddr of the first PT_LOAD (file offset 0)
EXIDX_V, EXIDX_SZ = 0x7518D8, 0xD10
STUB_V = EXIDX_V + EXIDX_SZ - 0x100  # 0x7524e8, inside the R+E segment
SINK_V = STUB_V + 0xC0
LOG_MOV, LOG_BL = 0x4C0374, 0x4C0378
STOCK_SINK = 0x4BFC94
LOG_ORIG = {LOG_MOV: 0xE3A00001,                                       # mov r0, #1
            LOG_BL: 0xEB000000 | (((STOCK_SINK - (LOG_BL + 8)) >> 2) & 0xFFFFFF)}   # bl 0x4bfc94


def bl(src, dst):
    return 0xEB000000 | (((dst - (src + 8)) >> 2) & 0xFFFFFF)


ENTRY_ASM = """
    ldr r0, [sp, #8]
    sub sp, sp, #0x480
    mov r1, sp
    ldr r3, [pc, #0x80]
    blx r3
    mov r4, r0
    add r5, sp, #0x400
    add r6, pc, #0x74
copy:
    ldrb r1, [r6], #1
    strb r1, [r5], #1
    cmp r1, #0
    bne copy
    sub r5, r5, #1
    mov r0, #8
hexloop:
    subs r0, r0, #1
    mov r2, r0, lsl #2
    mov r1, r4, lsr r2
    and r1, r1, #0xf
    cmp r1, #10
    addlt r1, r1, #0x30
    addge r1, r1, #0x57
    strb r1, [r5], #1
    cmp r0, #0
    bne hexloop
    mov r1, #10
    strb r1, [r5], #1
    mov r2, r5
    add r1, sp, #0x400
    sub r2, r2, r1
    mov r0, #2
    mov r7, #4
    svc #0
    cmp r4, #0
    moveq r0, #0
    movne r0, #1
    mov r7, #1
    svc #0
"""

SINK_ASM = """
    mov r1, r0
    mov r2, #0
strlen:
    ldrb r3, [r0, r2]
    cmp r3, #0
    addne r2, r2, #1
    bne strlen
    mov r0, #2
    mov r7, #4
    svc #0
    bx lr
"""


def main():
    rootfs, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    src = rootfs / "usr/bin/voip"
    dst = out / "voip_harness"
    # build the patched image in memory first; the copy on disk is only ever written complete

    ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_ARM)
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    code = bytes(ks.asm(ENTRY_ASM, STUB_V)[0])
    assert len(code) == 37 * 4, len(code)
    stub = code + struct.pack("<I", CHECK_ROM_FILE) + b"UpgradeImpl_CheckRomFile ret=0x\0"
    assert len(stub) == 184
    sink = bytes(ks.asm(SINK_ASM, SINK_V)[0])
    first = next(md.disasm(sink, SINK_V))
    assert first.mnemonic == "mov" and first.op_str == "r1, r0" and len(sink) <= 0x40, sink.hex()

    orig = src.read_bytes()
    buf = bytearray(orig)
    old_entry = struct.unpack_from("<I", buf, 0x18)[0]
    struct.pack_into("<I", buf, 0x18, STUB_V)
    off = STUB_V - BASE
    buf[off:off + len(stub)] = stub
    buf[off + 0xC0:off + 0xC0 + len(sink)] = sink
    # log sink redirect
    for a, want in LOG_ORIG.items():
        assert struct.unpack_from("<I", orig, a - BASE)[0] == want, f"unexpected code at 0x{a:x}"
    struct.pack_into("<I", buf, LOG_MOV - BASE, 0xE1A00005)                  # mov r0, r5
    struct.pack_into("<I", buf, LOG_BL - BASE, bl(LOG_BL, SINK_V))
    # the patched copy is complete: entry == stub, both stubs and the two log edits in place
    assert struct.unpack_from("<I", buf, 0x18)[0] == STUB_V
    assert buf[LOG_BL - BASE:LOG_BL - BASE + 4] == struct.pack("<I", bl(LOG_BL, SINK_V))
    dst.write_bytes(buf)
    dst.chmod(0o755)
    assert struct.unpack_from("<I", dst.read_bytes(), 0x18)[0] == STUB_V

    diff = [i for i in range(len(buf)) if buf[i] != orig[i]]
    import hashlib
    lines = [f"original usr/bin/voip: {len(orig)} bytes, sha256 {hashlib.sha256(orig).hexdigest()}",
             f"entry-patch copy voip_harness: sha256 {hashlib.sha256(bytes(buf)).hexdigest()}",
             f"bytes differing from the original: {len(diff)}",
             f"  0x{diff[0]:06x}-0x{diff[0]+3:06x}  e_entry 0x{old_entry:x} -> 0x{STUB_V:x}",
             f"  0x{off:06x}-0x{off+len(stub)-1:06x}  entry stub (tail of .ARM.exidx, vaddr 0x{STUB_V:x})",
             f"  0x{off+0xC0:06x}-0x{off+0xC0+len(sink)-1:06x}  log sink stub (vaddr 0x{SINK_V:x})",
             f"  0x{LOG_MOV-BASE:06x}  {LOG_ORIG[LOG_MOV]:08x} -> e1a00005  mov r0, r5",
             f"  0x{LOG_BL-BASE:06x}  {LOG_ORIG[LOG_BL]:08x} -> {struct.unpack_from('<I', buf, LOG_BL-BASE)[0]:08x}  bl 0x{SINK_V:x}"]
    gate = bytearray(orig[CHECK_ROM_FILE - BASE:CHECK_ROM_FILE - BASE + 0x1A0])
    assert buf[CHECK_ROM_FILE - BASE:CHECK_ROM_FILE - BASE + 0x1A0] == gate
    lines.append(f"UpgradeImpl_CheckRomFile 0x{CHECK_ROM_FILE:x}..0x{CHECK_ROM_FILE+0x1a0:x}: identical ({len(gate)} bytes)")
    for a, n in ((0x4A8BD8, 0x3E4), (0x4A8A00, 0x1DC), (0xD8D5C, 0x120)):
        assert buf[a - BASE:a - BASE + n] == orig[a - BASE:a - BASE + n]
        lines.append(f"0x{a:06x}..0x{a+n:x}: identical ({n} bytes)")
    (out / "harness_diff.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    for i in md.disasm(code, STUB_V):
        print(f"  {i.address:8x}  {' '.join(f'{b:02x}' for b in i.bytes)}  {i.mnemonic:<6} {i.op_str}")


if __name__ == "__main__":
    main()
