"""Unpack the Magewell Ultra Stream ZIP -> MRFS v2 container -> FIT -> ramdisk (xz/newc).

Usage: python -I unpack.py <firmware.zip> <dest_dir>

Layout notes (verified against the real file):
  ZIP holds three .mwf files (hardware rev C / D / E, all version 1.5.372).
  .mwf  = "MRFS" v2 container: header, then N 64-byte entries at 48+64*j
          (<32s name, <I offset, <I size, <I crc32, <I expanded size>).
  itb.normal = U-Boot FIT ( flattened device tree ) holding kernel@1 (ARM zImage)
          and ramdisk@1 (xz -> newc cpio).
"""
import hashlib
import lzma
import stat
import struct
import subprocess
import sys
import zlib
import zipfile
from pathlib import Path

fw_zip = Path(sys.argv[1])
dest = Path(sys.argv[2])
REVS = ("c", "d", "e")


def fit(data):
    magic, sz, off_dt_struct, strings = struct.unpack_from(">4I", data)
    assert magic == 0xD00DFEED and sz == len(data), "not a DTB"
    p = off_dt_struct  # FDT_BEGIN_NODE walk starts at off_dt_struct from the header
    stack = []
    while p < strings:
        tag, = struct.unpack_from(">I", data, p)
        p += 4
        if tag == 1:
            end = data.index(0, p)
            stack.append(data[p:end].decode())
            p = (end + 4) & ~3
        elif tag == 2:
            stack.pop()
        elif tag == 3:
            n, idx = struct.unpack_from(">II", data, p)
            idx += strings
            key = data[idx:data.index(0, idx)].decode()
            p += 8
            yield "/".join(stack), key, data[p:p + n], p
            p = (p + n + 3) & ~3
        elif tag == 9:  # FDT_END
            break
        else:
            assert tag == 4, tag


def cpio_entries(c):
    """Yield (mode, name, filepos, size) for every newc entry."""
    i = 0
    while True:
        assert c[i:i + 6] == b"070701", "bad cpio magic at %d" % i
        h = [int(c[j:j + 8], 16) for j in range(i + 6, i + 110, 8)]
        n = c[i + 110:i + 109 + h[11]].decode()
        if n == "TRAILER!!!":
            break
        path = Path(n)
        assert not path.is_absolute() and ".." not in path.parts
        yield h[1], n, i + 110 + h[11] + (-h[11] % 4 if False else 0), h[6]
        i = (((i + 110 + h[11] + 3) & ~3) + h[6] + 3) & ~3


def sha(b):
    return hashlib.sha256(b).hexdigest()


print("ZIP sha256", sha(fw_zip.read_bytes()))
dest.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(fw_zip) as z:
    for info in z.infolist():
        print("ZIP member", info.filename, info.file_size)
    for rev in REVS:
        name = "ultra_stream_hdmi_rev_%s_1_5_372.mwf" % rev
        b = z.read(name)
        (dest / Path(name).name).write_bytes(b)
        assert b[:4] == b"MRFS"
        version, count = struct.unpack_from("<II", b, 8)
        assert (version, count) == (2, 5), (version, count)
        print("\n===", name, len(b), "bytes sha256", sha(b), "MRFS v%d entries=%d" % (version, count))
        print("header[0:0x30] =", b[:0x30].hex())
        d = dest / rev
        d.mkdir()
        for j in range(count):
            nm, off, n, crc, expanded = struct.unpack_from("<32sIIII", b, 48 + 64 * j)
            nm = nm.rstrip(b"\0").decode()
            chunk = b[off:off + n]
            assert len(chunk) == n and zlib.crc32(chunk) == crc, nm
            print("  entry %-12s off=0x%08x size=%-9d crc32=%08x expanded=%d" % (nm, off, n, crc, expanded))
            if expanded:
                chunk = zlib.decompress(chunk)
                assert len(chunk) == expanded
            (d / nm).write_bytes(chunk)
            if nm != "itb.normal":
                continue
            for node, k, x, p in fit(chunk):
                if k == "data":
                    label = node.split("/")[-1]
                    print("    FIT %-22s data off=0x%08x len=%d sha256=%s" % (node, p, len(x), sha(x)))
                    (d / label).write_bytes(x)
                elif k in ("description", "type", "arch", "os", "compression", "load", "entry", "kernel", "ramdisk"):
                    print("    FIT %-22s %s=%r" % (node, k, x))
        c = lzma.decompress((d / "ramdisk@1").read_bytes())
        (d / "ramdisk.cpio").write_bytes(c)
        ents = list(cpio_entries(c))
        print("  ramdisk.cpio", len(c), "bytes sha256", sha(c), "entries", len(ents))
        # Device nodes stay in the guest archive; do not create them on the host.
        print("  device nodes in archive:", [n for m, n, _, _ in ents if stat.S_ISCHR(m) or stat.S_ISBLK(m)])
        root = d / "rootfs"
        root.mkdir()
        subprocess.run(["cpio", "--quiet", "-idm", "--no-absolute-filenames", "--no-preserve-owner",
                        "-f", "dev/*", "./dev/*"], cwd=root, input=c, check=True)

print("\n=== sha256 of key files per revision ===")
for rel in ("usr/bin/sbox", "usr/sbin/nginx", "usr/lib/libmw_upgrade.so.0.4.161", "usr/lib/libmw_firmware.so.0.4.161",
            "bin/busybox.nosuid", "etc/nginx/nginx.conf", "usr/share/web-data/index.html"):
    row = []
    for rev in REVS:
        p = dest / rev / "rootfs" / rel
        row.append("%s=%s" % (rev, sha(p.read_bytes())[:16] if p.exists() else "missing"))
    print("%-40s %s" % (rel, "  ".join(row)))
print("done")
