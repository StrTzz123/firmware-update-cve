#!/usr/bin/env python3
"""B15-06 Planex SZXG-0008IM-HC: unpack the vendor package and re-verify the bix header CRCs.

Layers: ZIP -> SZXG0008IMHC_v11025.bix (64-byte "bix" header) -> LZMA-alone kernel image
(Linux 3.18.24 + gzip newc CPIO initramfs at 0x4872d8) -> rootfs (sqfs.img / modsqfs.img are
SquashFS 4.0/xz and are extracted separately with unsquashfs).

Only the Python standard library is used. Device nodes are never created on the host
(they are listed in <out>/initramfs-dev-nodes.txt instead).

usage: unpack_fw.py <firmware.zip> <outdir>
"""
import lzma, os, struct, sys, zipfile, zlib

BIX_HDR = 64
CPIO_OFF = 0x4872D8          # gzip member inside the decompressed kernel image


def bix_info(bix):
    """Parse the 64-byte bix header and recompute both CRC32 fields with zlib.crc32."""
    hdr = bytearray(bix[:BIX_HDR])
    magic, hcrc, ts, size, daddr, entry, dcrc = struct.unpack_from(">7I", hdr, 0)
    stored_hcrc, stored_dcrc = hcrc, dcrc
    struct.pack_into(">I", hdr, 4, 0)                  # CRC field zeroed before hashing
    calc_hcrc = zlib.crc32(bytes(hdr)) & 0xFFFFFFFF
    calc_dcrc = zlib.crc32(bix[BIX_HDR:BIX_HDR + size]) & 0xFFFFFFFF
    return dict(magic=magic, header_crc=stored_hcrc, header_crc_calc=calc_hcrc,
                header_crc_ok=stored_hcrc == calc_hcrc, timestamp=ts, size=size,
                data_addr=daddr, entry=entry, data_crc=stored_dcrc, data_crc_calc=calc_dcrc,
                data_crc_ok=stored_dcrc == calc_dcrc,
                image_name=bix[0x20:0x40].split(b"\0")[0].decode("latin1"),
                file_size=len(bix))


def unpack_newc(data, outdir):
    """Extract a newc CPIO archive (two passes so hard-link groups work)."""
    entries, off, skipped = [], 0, []
    while off + 110 <= len(data):
        if data[off:off + 6] != b"070701":
            break
        f = lambda i: int(data[off + 6 + 8 * i: off + 14 + 8 * i], 16)
        ino, mode, nlink, fsize, namesize = f(0), f(1), f(4), f(6), f(11)
        name = data[off + 110: off + 110 + namesize - 1].decode("utf-8", "replace")
        off = (off + 110 + namesize + 3) & ~3
        body = data[off: off + fsize]
        off = (off + fsize + 3) & ~3
        if name == "TRAILER!!!":
            break
        entries.append(dict(ino=ino, mode=mode, nlink=nlink, size=fsize, name=name, body=body))
    last = {}
    for e in entries:                                   # data lives in the last member of a link group
        last[(e["ino"], e["nlink"])] = e
    for e in entries:
        typ, name = e["mode"] & 0o170000, e["name"].lstrip("./")
        if name.startswith("dev/") or typ == 0o020000 or typ == 0o060000 or typ == 0o010000:
            skipped.append("%06o %d %d %s" % (e["mode"], (e["mode"] >> 8) & 0xfff, e["ino"], name))
            continue
        path = os.path.join(outdir, name)
        if typ == 0o040000:
            os.makedirs(path, exist_ok=True)
        elif typ == 0o120000:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            if not os.path.lexists(path):
                os.symlink(e["body"].split(b"\0")[0].decode("utf-8", "replace"), path)
        elif typ == 0o100000:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            src = last.get((e["ino"], e["nlink"]), e)
            with open(path, "wb") as fh:
                fh.write(src["body"])
            os.chmod(path, e["mode"] & 0o7777)
    return skipped


def main():
    fw, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    with zipfile.ZipFile(fw) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".bix")
                 and "__MACOSX" not in n and not os.path.basename(n).startswith("._")]
        print("[zip] members:", len(z.namelist()), "| bix:", names)
        bix = z.read(names[0])
    open(os.path.join(out, os.path.basename(names[0])), "wb").write(bix)
    info = bix_info(bix)
    for k, v in info.items():
        print("[bix] %-16s %s" % (k, hex(v) if isinstance(v, int) and k not in ("file_size", "size", "timestamp") else v))
    kernel = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(bix[BIX_HDR:])
    open(os.path.join(out, "kernel.bin"), "wb").write(kernel)
    print("[lzma] kernel.bin bytes:", len(kernel))
    z = zlib.decompressobj(31)
    cpio = z.decompress(kernel[CPIO_OFF:])
    open(os.path.join(out, "initramfs.cpio"), "wb").write(cpio)
    print("[gzip@0x%x] initramfs.cpio bytes: %d (gzip stream complete: %s)" % (CPIO_OFF, len(cpio), z.eof))
    root = os.path.join(out, "rootfs")
    skipped = unpack_newc(cpio, root)
    open(os.path.join(out, "initramfs-dev-nodes.txt"), "w").write("\n".join(skipped) + "\n")
    print("[cpio] extracted to", root, "| device nodes skipped on host:", len(skipped))


if __name__ == "__main__":
    main()
