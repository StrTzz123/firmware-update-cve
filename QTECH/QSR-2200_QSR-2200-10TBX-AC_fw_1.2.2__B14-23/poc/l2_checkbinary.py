#!/usr/bin/env python3
"""Level-2 (qemu-user) harness: run the vendor's own firmware-image check on a forged package.

`fs.checkBinary` (qdman, Go/aarch64, VA 0x726990) is the function the CLI `copy ... flash:image/...`
path uses before anything is written to /boot: it unpacks the .bin with go-unarr, verifies the
keyless CRC-32 framing of METAINFO (parseMeta) and compares per-file MD5s (checkFileCorruptions).

To execute that unmodified function outside the switch, `main.main` of a SCRATCH COPY of qdman is
replaced by a small stub that
    data := os.ReadFile(PATH); extra, err := fs.checkBinary(data, nil); print(err)
and the result is printed with write(2). The stub keeps main.main's stack frame layout (0x1a0 bytes,
zeroed locals) so the Go scheduler/GC still see a consistent stack. The original binary is untouched.

usage: python3 -I l2_checkbinary.py <qdman> <rootfs> <work_dir> <file.bin> [<file.bin> ...]
       (needs clang, bwrap and qemu-aarch64; each file is checked inside a bwrap jail)
"""
import os
import shlex
import struct
import subprocess
import sys
from pathlib import Path

MAIN_MAIN = 0x10393b0        # main.main (pclntab); its first 0x20 bytes (stack check + frame) are kept
OS_READFILE = 0x500e40       # os.ReadFile(name string) ([]byte, error)
FS_CHECKBINARY = 0x726990    # qdman/components/fs.checkBinary(data []byte, logger) ([]byte, error)
FILE_OFF_DELTA = 0x400000    # VA -> file offset for this PIE
GUEST_PATH = '/qtech/qprobe'

ASM = r"""
.text
.globl _start
_start:                           // entered right after the original prologue (0x20 bytes kept):
                                 // stack check done, 0x1a0-byte frame allocated, FP/LR saved at its top
    .rept   25                    // zero the locals [sp, sp+0x190): never show stale words to the GC
    stp     xzr, xzr, [sp], #16
    .endr
    str     xzr, [sp]
    sub     sp, sp, #0x190

    adr     x0, path              // data, err := os.ReadFile(PATH)
    mov     x1, #PLEN
    .word   0xdead0002            // bl    os.ReadFile                   (patched)
    cbnz    x3, readerr

    mov     x3, xzr               // err = fs.checkBinary(data, nil)     (nil logger = no log output)
    mov     x4, xzr
    .word   0xdead0003            // bl    fs.checkBinary                (patched)
    cbz     x3, accepted          // returns ([]byte, error): error interface is (x3 itab, x4 data)
    mov     x19, x3               // msg := err.Error()   (itab.fun[0], receiver in x0)
    mov     x0, x4
    ldr     x1, [x19, #24]
    blr     x1
    mov     x21, x0
    mov     x20, x1
    adr     x1, m_prefix
    mov     x2, #16
    bl      put
    bl      put_path
    adr     x1, m_eq
    mov     x2, #5
    bl      put
    mov     x1, x21
    mov     x2, x20
    bl      put
    adr     x1, m_nl
    mov     x2, #1
    bl      put
    mov     x0, #1
    b       finish

accepted:
    adr     x1, m_prefix
    mov     x2, #16
    bl      put
    bl      put_path
    adr     x1, m_eqnil
    mov     x2, #10
    bl      put
    mov     x0, #0
    b       finish

readerr:
    adr     x1, m_readerr
    mov     x2, #MREADERR_LEN
    bl      put
    mov     x0, #2

finish:
    mov     x8, #94               // exit_group(code)
    svc     #0

put:                              // write(1, x1, x2)   -- clobbers x0/x1/x2/x8 only
    mov     x0, #1
    mov     x8, #64
    svc     #0
    ret
put_path:
    adr     x1, path
    mov     x2, #PLEN
    b       put

path:
    .asciz "{path}"
    .equ    PLEN, . - path - 1
m_prefix:  .ascii "fs.checkBinary(\""
m_eq:      .ascii ") = "
m_eqnil:   .ascii ") = <nil>\n"
m_nl:      .ascii "\n"
m_readerr: .ascii "os.ReadFile failed (error interface != nil)\n"
    .equ    MREADERR_LEN, . - m_readerr
"""


def assemble(src_path, work):
    obj = work / 'stub.o'
    subprocess.run(['clang', '-target', 'aarch64-linux-gnu', '-c', str(src_path), '-o', str(obj)], check=True)
    b = obj.read_bytes()
    shoff, = struct.unpack_from('<Q', b, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', b, 0x3A)
    secs = [struct.unpack_from('<IIQQQQ', b, shoff + i * shentsize) for i in range(shnum)]
    stro = secs[shstrndx][4]
    for name, typ, flags, addr, off, size in secs:
        nm = b[stro + name:b.index(b'\0', stro + name)]
        if nm == b'.text':
            return b[off:off + size]
    raise SystemExit('no .text in stub object')


def link_stub(code, stub_va):
    """Replace the three marker words with the real branch encodings."""
    out = bytearray(code)
    targets = {0xdead0002: ('bl', OS_READFILE), 0xdead0003: ('bl', FS_CHECKBINARY)}
    for off in range(0, len(out) - 3, 4):
        w, = struct.unpack_from('<I', out, off)
        if w in targets:
            kind, target = targets[w]
            pc = stub_va + off
            rel = (target - pc) >> 2
            if kind == 'bl':
                enc = 0x94000000 | (rel & 0x03FFFFFF)
            else:
                enc = 0x54000001 | ((rel & 0x7FFFF) << 5)   # B.cond LS (cond = 9)
                enc = 0x54000000 | ((rel & 0x7FFFF) << 5) | 9
            struct.pack_into('<I', out, off, enc)
            assert not any(struct.unpack_from('<I', out, o)[0] in targets for o in (off,)), 'marker left'
    assert b'\x01\x00\xad\xde' not in out and b'\x02\x00\xad\xde' not in out and b'\x03\x00\xad\xde' not in out
    return bytes(out)


def main():
    qdman, rootfs, work = (Path(x).resolve() for x in sys.argv[1:4])
    files = [Path(x).resolve() for x in sys.argv[4:]]
    work.mkdir(parents=True, exist_ok=True)
    src = work / 'stub.s'
    src.write_text(ASM.replace('{path}', GUEST_PATH))
    code = link_stub(assemble(src, work), MAIN_MAIN + 0x20)
    print('stub: %d bytes at main.main+0x20 (0x%x); main.main body size %d' % (
        len(code), MAIN_MAIN + 0x20, 2352 - 0x20))
    assert len(code) <= 2352 - 0x20 - 16
    patched = work / 'qdman_l2'
    blob = bytearray(qdman.read_bytes())
    off = MAIN_MAIN + 0x20 - FILE_OFF_DELTA
    orig = bytes(blob[off:off + 0x20])
    blob[off:off + len(code)] = code
    patched.write_bytes(blob)
    patched.chmod(0o755)
    print('patched copy: %s (sha256 differs from vendor only in main.main; first 0x20 bytes kept: %s)'
          % (patched.name, orig.hex()))
    rc_all = 0
    for f in files:
        cmd = ['bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--clearenv',
               '--ro-bind', str(rootfs), '/', '--dev', '/dev', '--ro-bind', '/proc', '/proc', '--tmpfs', '/tmp',
               '--ro-bind', str(patched), '/qtech/qdman', '--ro-bind', str(f), GUEST_PATH,
               '--ro-bind', '/usr/bin/qemu-aarch64', '/qtech/qpwe',
               '--setenv', 'GOGC', 'off', '--chdir', '/',
               # the host emulator (static-pie) is bound over an existing file of the vendor rootfs
               '/qtech/qpwe', '-L', '/', '/qtech/qdman']
        (work / (f.stem + '.cmd')).write_text(shlex.join(cmd) + '\n')
        try:
            r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=420)
            out = r.stdout.decode('utf-8', 'replace')
            err = r.stderr.decode('utf-8', 'replace')
            rc = r.returncode
        except subprocess.TimeoutExpired:
            out, err, rc = '', 'TIMEOUT', -9
        (work / (f.stem + '.out')).write_text(out)
        (work / (f.stem + '.err')).write_text(err)
        print('--- %s  exit=%d' % (f.name, rc))
        print(out.rstrip())
        tail = [ln for ln in err.splitlines() if ln.strip()][-6:]
        for ln in tail:
            print('    [stderr] ' + ln[:200])
        rc_all |= (rc != 0)


if __name__ == '__main__':
    main()
