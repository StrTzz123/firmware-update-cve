#!/usr/bin/env python3
"""B10-11 unpack helper (stdlib only).

  unpack_wic.py table  <image.wic>                      -> print the MBR partition table
  unpack_wic.py carve  <image.wic> <outdir> [n...]      -> carve partition n (default: all) to <outdir>/p<N>_<tag>.img

The TI ".wic" image is a plain MBR disk image (p1 = FAT boot, p2 = ext4 rootfs).
"""
import os
import struct
import sys


def read_table(img):
    with open(img, "rb") as f:
        mbr = f.read(512)
    if mbr[510:512] != b"\x55\xaa":
        raise SystemExit("no MBR signature 0x55AA at offset 510")
    parts = []
    for i in range(4):
        e = mbr[446 + 16 * i: 446 + 16 * (i + 1)]
        status, _, _, _, ptype, _, _, _, lba, cnt = struct.unpack("<BBBBBBBBII", e)
        parts.append((status, ptype, lba, cnt))
    return mbr, parts


def fs_hint(img, lba, cnt):
    """Return (tag, description) from on-disk magic bytes (read-only)."""
    with open(img, "rb") as f:
        f.seek(lba * 512)
        boot = f.read(512)
        tag, desc = "raw", "unknown"
        if boot[510:512] == b"\x55\xaa" and (boot[0] == 0xEB or boot[0] == 0xE9 or boot[0] == 0xF0):
            oem = boot[3:11].decode("ascii", "replace")
            fat_type = boot[82:86]
            tag = "vfat"
            desc = "FAT boot sector, OEM=%r, fstype=%r" % (oem, fat_type)
        f.seek(lba * 512 + 1024 + 0x38)
        if f.read(2) == b"\x53\xef":
            f.seek(lba * 512 + 1024)
            sb = f.read(264)
            label = sb[120:136].rstrip(b"\x00").decode("ascii", "replace")
            blocks = struct.unpack("<I", sb[4:8])[0]
            log_bs = struct.unpack("<I", sb[24:28])[0]
            feat = struct.unpack("<I", sb[92:96])[0] & 0x3f  # compatible feature set
            tag = "ext4"
            desc = "ext2/3/4 magic 0xEF53, label=%r, size=%d MiB, incompat=0x%x" % (
                label, blocks * (1024 << log_bs) >> 20, feat)
        return tag, desc


def cmd_table(img):
    mbr, parts = read_table(img)
    print("image: %s (%d bytes)" % (img, os.path.getsize(img)))
    print("disk signature: 0x%08x" % struct.unpack("<I", mbr[440:444])[0])
    print("%-3s %-7s %-6s %-10s %-12s %-8s %s" % ("#", "status", "type", "startLBA", "sectors", "sizeMiB", "filesystem"))
    for i, (status, ptype, lba, cnt) in enumerate(parts, 1):
        if cnt == 0:
            continue
        tag, desc = fs_hint(img, lba, cnt)
        print("p%-2d 0x%02x    0x%02x   %-10d %-12d %-8.1f %s" % (i, status, ptype, lba, cnt, cnt * 512 / 1048576.0, desc))


def cmd_carve(img, outdir, wanted):
    _, parts = read_table(img)
    os.makedirs(outdir, exist_ok=True)
    for i, (status, ptype, lba, cnt) in enumerate(parts, 1):
        if cnt == 0 or (wanted and i not in wanted):
            continue
        tag, _ = fs_hint(img, lba, cnt)
        out = os.path.join(outdir, "p%d_%s.img" % (i, tag))
        with open(img, "rb") as src, open(out, "wb") as dst:
            src.seek(lba * 512)
            left = cnt * 512
            while left:
                chunk = src.read(min(1 << 24, left))
                if not chunk:
                    break
                dst.write(chunk)
                left -= len(chunk)
        print("p%d type=0x%02x start=%d sectors=%d -> %s (%d bytes)" % (i, ptype, lba, cnt, out, os.path.getsize(out)))


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    cmd, img = sys.argv[1], sys.argv[2]
    if cmd == "table":
        cmd_table(img)
    elif cmd == "carve":
        wanted = {int(a) for a in sys.argv[4:]}
        cmd_carve(img, sys.argv[3], wanted)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
