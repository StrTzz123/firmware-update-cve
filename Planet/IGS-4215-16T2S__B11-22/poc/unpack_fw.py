#!/usr/bin/env python3
"""B11-22 (Planet IGS-4215-16T2S, FW 1.305b241008): unpack the firmware with the Python standard library.

  zip -> IGS-4215-16T2S_v1.305b241008.bix
      -> 64-byte big-endian "bix" header (magic 0x83800000, header CRC32, image size, load, entry, data CRC32)
      -> gzip "vmlinux_org.bin" (kernel, 8253865 bytes, Linux 2.6.19 MIPS32 BE)
      -> gzip stream at kernel+0x285000 -> newc CPIO initramfs (6206464 bytes; /init, busybox, /etc, /sqfs.img, /modsqfs.img)

The two *.img files use a vendor-modified big-endian SquashFS 3.1 (magic "qshs", LZMA-alone blocks); they are
expanded by unpack_qshs.sh (unsquashfs + the small uncompress() interposer qshs_lzma.c).

usage: python3 -I unpack_fw.py <FW zip> <workdir>
writes <workdir>/x/{IGS-4215-16T2S_v1.305b241008.bix,vmlinux_org.bin,initramfs.cpio,rootfs/}
"""
import gzip, hashlib, os, struct, sys, zipfile, zlib

BIX_MAGIC = 0x83800000
HDR = 64
INITRAMFS_OFF = 0x285000


def bix_header(bix):
    """Decode the 64-byte bix header and recompute what the vendor sal_sys_fwImageCrc32_check() compares."""
    hdr = bytearray(bix[:HDR])
    magic, hcrc, flags, size, load, entry, dcrc = struct.unpack_from(">7I", hdr, 0)
    name = bytes(hdr[0x20:0x40]).split(b"\0")[0].decode("latin1")
    zeroed = bytearray(hdr)
    struct.pack_into(">I", zeroed, 4, 0)
    calc_hcrc = zlib.crc32(bytes(zeroed)) & 0xFFFFFFFF
    calc_dcrc = zlib.crc32(bix[HDR:HDR + size]) & 0xFFFFFFFF
    return dict(magic=magic, header_crc=hcrc, flags=flags, image_size=size, load_address=load, entry_point=entry,
                data_crc=dcrc, image_name=name, tail=len(bix) - HDR - size,
                header_crc_ok=(calc_hcrc == hcrc), data_crc_ok=(calc_dcrc == dcrc),
                magic_ok=(magic == BIX_MAGIC))


def unpack_cpio(cpio, dest):
    """Extract a newc CPIO archive; device nodes are listed but not created (the VM gets the original archive)."""
    off, files, skipped = 0, 0, []
    while off + 110 <= len(cpio):
        assert cpio[off:off + 6] == b"070701", "bad newc header at %#x" % off
        hdr = cpio[off:off + 110]
        f = lambda i: int(hdr[6 + 8 * i:14 + 8 * i], 16)
        mode, filesize, namesize = f(1), f(6), f(11)
        name = bytes(cpio[off + 110:off + 110 + namesize])[:-1].decode("latin1")
        off = (off + 110 + namesize + 3) & ~3
        data = bytes(cpio[off:off + filesize])
        off = (off + filesize + 3) & ~3
        if name == "TRAILER!!!":
            break
        path = os.path.join(dest, name.lstrip("/"))
        if mode & 0o170000 == 0o040000:                       # directory
            os.makedirs(path, exist_ok=True)
        elif mode & 0o170000 == 0o120000:                     # symlink
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if not os.path.lexists(path):
                os.symlink(data.split(b"\0")[0].decode("latin1"), path)   # target is stored NUL-terminated
            files += 1
        elif mode & 0o170000 == 0o100000:                     # regular file
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fp:
                fp.write(data)
            os.chmod(path, mode & 0o7777)
            files += 1
        else:
            skipped.append((name, oct(mode)))
    return files, skipped


def main():
    src, work = sys.argv[1], os.path.abspath(sys.argv[2])
    x = os.path.join(work, "x")
    os.makedirs(x, exist_ok=True)
    blob = open(src, "rb").read()
    print("[zip]    %s  sha256=%s" % (os.path.basename(src), hashlib.sha256(blob).hexdigest()))
    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        bix_name = [n for n in names if n.lower().endswith(".bix")]
        assert len(bix_name) == 1, names
        bix = z.read(bix_name[0])
    open(os.path.join(x, os.path.basename(bix_name[0])), "wb").write(bix)
    h = bix_header(bix)
    print("[bix]    %s  %d bytes" % (bix_name[0], len(bix)))
    for k, v in h.items():
        print("           %-12s %s" % (k, ("%#010x" % v) if isinstance(v, int) and k in
                                       ("magic", "header_crc", "flags", "load_address", "entry_point", "data_crc") else v))
    kernel = gzip.decompress(bix[HDR:])
    open(os.path.join(x, "vmlinux_org.bin"), "wb").write(kernel)
    print("[kernel] gzip payload -> vmlinux_org.bin %d bytes, sha256=%s" % (len(kernel), hashlib.sha256(kernel).hexdigest()))
    assert kernel[INITRAMFS_OFF:INITRAMFS_OFF + 2] == b"\x1f\x8b"
    cpio = gzip.decompress(kernel[INITRAMFS_OFF:])
    open(os.path.join(x, "initramfs.cpio"), "wb").write(cpio)
    print("[initrd] gzip at kernel+%#x -> initramfs.cpio %d bytes (newc magic %r), sha256=%s" % (
        INITRAMFS_OFF, len(cpio), cpio[:6], hashlib.sha256(cpio).hexdigest()))
    rootfs = os.path.join(x, "rootfs")
    os.makedirs(rootfs, exist_ok=True)
    files, skipped = unpack_cpio(cpio, rootfs)
    print("[rootfs] %d regular files extracted to %s; %d device nodes skipped (guest-only)" % (files, rootfs, len(skipped)))
    for img in ("sqfs.img", "modsqfs.img"):
        p = os.path.join(rootfs, img)
        d = open(p, "rb").read()
        print("[qshs]   %s %d bytes magic=%r sha256=%s" % (img, len(d), d[:4], hashlib.sha256(d).hexdigest()))


if __name__ == "__main__":
    main()
