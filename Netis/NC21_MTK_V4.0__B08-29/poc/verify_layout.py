#!/usr/bin/env python3
"""Re-derive the firmware layout of Netis NC21 B08-29 from the raw file (stdlib only, read-only)."""
import hashlib, struct, sys, zlib, os

fw = sys.argv[1]
out_dir = sys.argv[2]
data = open(fw, "rb").read()
print("file size:", len(data))
print("sha256   :", hashlib.sha256(data).hexdigest())

# U-Boot legacy uImage header (64 bytes, big-endian fields)
h = data[:64]
magic, hcrc, time_s, size_s, load, ep, dcrc, os_, arch, typ, comp = struct.unpack(">IIIIIIIBBBB", h[:32])
name = h[32:64].rstrip(b"\x00").decode("latin1")
print("uImage magic: 0x%08x  hcrc=0x%08x  image_size=%d  load=0x%08x  ep=0x%08x" % (magic, hcrc, size_s, load, ep))
print("uImage os=%d arch=%d type=%d comp=%d  name=%r" % (os_, arch, typ, comp, name))
crc_of_hdr = zlib.crc32(h[:4] + b"\x00\x00\x00\x00" + h[8:]) & 0xFFFFFFFF
print("header crc32 recomputed: 0x%08x  %s" % (crc_of_hdr, "OK" if crc_of_hdr == hcrc else "MISMATCH"))
print("kernel data crc32: 0x%08x (declared)" % dcrc)
print("payload[0:8] @0x40:", data[0x40:0x48].hex(), "(5d 00 00 = LZMA alone)")

# locate squashfs (little-endian magic 'hsqs')
sq_off = data.find(b"hsqs")
print("first squashfs magic at: %d (0x%x)" % (sq_off, sq_off))
# squashfs superblock (le): magic u32, inodes u32, mkfs_time u32, block_size u32, fragments u32,
# compression u16, block_log u16, flags u16, no_ids u16, s_major u16, s_minor u16, root_inode u64, ...
sb = data[sq_off:sq_off + 96]
s_magic, inodes, mkfs, bsize, frags, comp_id, blog, flags, noids, smaj, smin, root_ino, bytes_used = struct.unpack(
    "<IIIIIHHHHHHQQ", sb[:48])
print("squashfs: inodes=%d block_size=%d fragments=%d comp=%s version=%d.%d bytes_used=%d" % (
    inodes, bsize, frags, {1: "gzip", 2: "lzma", 3: "lzo", 4: "xz", 5: "zstd"}.get(comp_id, comp_id), smaj, smin, bytes_used))
sq = data[sq_off:sq_off + bytes_used]
print("squashfs slice: offset=%d (0x%x) size=%d sha256=%s" % (sq_off, sq_off, len(sq), hashlib.sha256(sq).hexdigest()))
tail = data[sq_off + bytes_used:]
print("tail after squashfs: %d bytes, distinct bytes = %s" % (len(tail), sorted(set(tail))))
open(os.path.join(out_dir, "rootfs.squashfs"), "wb").write(sq)
print("wrote", os.path.join(out_dir, "rootfs.squashfs"))
