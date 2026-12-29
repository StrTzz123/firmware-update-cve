#!/usr/bin/env python3
"""B07-23: unpack the vendor 'NVT initramfs' uImage (64-byte uImage header + lzop stream).

usage: unlzop.py <rootfs.ramdisk.bin.raw> <out.cpio>
lzop blocks are inflated with the host liblzo2 (ctypes lzo1x_decompress_safe); every block's
adler32 (F_ADLER32_D) is checked. Pure data decoding, nothing from the image is executed.
"""
import ctypes, struct, sys, zlib

src, dst = sys.argv[1], sys.argv[2]
d = open(src, "rb").read()
magic = d[:4]
assert magic == b"\x27\x05\x19\x56", "not a uImage"
size, load, ep, dcrc, hcrc = struct.unpack(">IIIII", d[12:32])
name = d[32:64].split(b"\x00")[0]
print("uImage: size=%d load=0x%x ep=0x%x name=%r" % (size, load, ep, name))
body = d[64:64 + size]
assert body[:9] == b"\x89LZO\x00\x0d\x0a\x1a\x0a", "not lzop"
ver, libver, need, method, level = struct.unpack(">HHHBB", body[9:17])
flags = struct.unpack(">I", body[17:21])[0]
filt = body[21]                                   # filter byte (always present in this writer)
mode = int.from_bytes(body[22:25], "big")
mtime_lo, mtime_hi = struct.unpack(">II", body[25:33])
name_len = body[33]
fname = body[34:34 + name_len]
hchk = struct.unpack(">I", body[34 + name_len:38 + name_len])[0]
calc = zlib.adler32(body[9:34 + name_len]) & 0xffffffff
print("lzop header: version=0x%04x lib=0x%04x need=0x%04x method=%d level=%d flags=0x%08x filter=0x%02x mode=0o%o mtime=0x%08x%08x name=%r"
      % (ver, libver, need, method, level, flags, filt, mode, mtime_hi, mtime_lo, fname))
print("header adler32 stored=0x%08x computed=0x%08x %s" % (hchk, calc, "OK" if hchk == calc else "MISMATCH"))

lzo = ctypes.CDLL("liblzo2.so.2")
lzo.lzo1x_decompress_safe.restype = ctypes.c_int
lzo.lzo1x_decompress_safe.argtypes = [ctypes.c_char_p, ctypes.c_ulong, ctypes.c_char_p, ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
work = ctypes.create_string_buffer(1 << 16)

pos = 38 + name_len
block_size = 0
out = bytearray()
nblk = 0
while True:
    out_len = struct.unpack(">I", body[pos:pos + 4])[0]
    pos += 4
    if out_len == 0:
        break
    if nblk == 0:
        block_size = out_len
    if out_len == block_size and struct.unpack(">I", body[pos:pos + 4])[0] > 0x400000:
        in_len = out_len                          # full block stored with implicit size
    else:
        in_len = struct.unpack(">I", body[pos:pos + 4])[0]
        pos += 4
    chk = struct.unpack(">I", body[pos:pos + 4])[0]
    pos += 4
    if not (0 < out_len <= 0x400000 and 0 < in_len <= 0x400000):
        sys.exit("bad block header at 0x%x: out=%d in=%d" % (pos, out_len, in_len))
    srcb = ctypes.create_string_buffer(body[pos:pos + in_len], in_len)
    pos += in_len
    dstb = ctypes.create_string_buffer(out_len)
    outl = ctypes.c_ulong(out_len)
    rc = lzo.lzo1x_decompress_safe(srcb, in_len, dstb, ctypes.byref(outl), work)
    if rc != 0:
        sys.exit("lzo rc=%d at block %d" % (rc, nblk))
    blk = dstb.raw[:outl.value]
    c = zlib.adler32(blk) & 0xffffffff
    if c != chk:
        sys.exit("adler mismatch block %d: %08x vs %08x" % (nblk, c, chk))
    out += blk
    nblk += 1
print("blocks=%d bytes=%d consumed=%d/%d" % (nblk, len(out), pos, len(body)))
assert out[:6] == b"070701", "output is not a newc cpio"
open(dst, "wb").write(out)
print("wrote", dst)
