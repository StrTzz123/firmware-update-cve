#!/usr/bin/env python3
"""B11-01 (Ruijie RG-EG2100-P, RGOS 11.9(4)B12P3) -- stdlib-only unpacker.

    python3 -I unpack.py <vendor.zip> <outdir>

<outdir>/zip/    : the ZIP members (install.bin is the RPM upgrade package)
<outdir>/cpio/   : files carried in the RPM payload (kernel, rootfs.ext3, u-boot, ...)
Nothing is executed; the ZIP and the gzip/cpio streams are only parsed.
"""
import gzip, os, struct, sys, zipfile, hashlib

def parse_newc(data, outdir):
    off, files = 0, []
    while off + 110 <= len(data):
        if data[off:off + 6] not in (b"070701", b"070702"):
            raise SystemExit("not a cpio newc archive at 0x%x" % off)
        f = [int(data[off + 6 + 8 * i: off + 14 + 8 * i], 16) for i in range(13)]
        mode, filesize, namesize = f[1], f[6], f[11]
        name = data[off + 110: off + 110 + namesize - 1].decode("utf-8", "replace")
        off = (off + 110 + namesize + 3) & ~3
        body = data[off: off + filesize]
        off = (off + filesize + 3) & ~3
        if name == "TRAILER!!!":
            break
        files.append((name, mode, filesize, body))
    os.makedirs(outdir, exist_ok=True)
    for name, mode, size, body in files:
        name = name.replace("..", "_").lstrip("/")
        if not (mode & 0o170000) == 0o100000:   # keep regular files only
            print("  skip non-regular %-40s mode=%o" % (name, mode)); continue
        p = os.path.join(outdir, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(body)
        print("  %-44s %10d bytes  mode=%o  sha256=%s" % (name, size, mode, hashlib.sha256(body).hexdigest()[:16]))
    return files

def main():
    zpath, out = sys.argv[1], sys.argv[2]
    zd = os.path.join(out, "zip"); os.makedirs(zd, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        for i in z.infolist():
            print("ZIP member: %-60s %10d -> %10d" % (i.filename, i.compress_size, i.file_size))
            if i.filename.endswith(".bin") or i.filename.lower().endswith((".txt", ".pdf")):
                z.extract(i, zd)
    bins = [n for n in os.listdir(zd) if n.endswith(".bin")]
    assert len(bins) == 1, bins
    rpm = os.path.join(zd, bins[0])
    blob = open(rpm, "rb").read()
    assert blob[:4] == b"\xed\xab\xee\xdb", "not an RPM lead"
    off = 96
    stores = []
    for hname in ("signature", "header"):
        magic, nindex, hsize = struct.unpack(">8sII", blob[off:off + 16])
        assert magic[:4] == b"\x8e\xad\xe8\x01", magic
        store = off + 16 + 16 * nindex
        stores.append((hname, off, nindex, store, hsize))
        print("RPM %s header: off=0x%x nindex=%d store=0x%x size=%d" % (hname, off, nindex, store, hsize))
        off = store + hsize
        if hname == "signature":
            off = (off + 7) & ~7          # only the signature header is 8-byte padded
    payload = blob[off:]
    print("RPM payload: off=0x%x len=%d magic=%s" % (off, len(payload), payload[:3].hex()))
    cpio = gzip.decompress(payload)
    print("payload decompressed: %d bytes, cpio magic=%s" % (len(cpio), cpio[:6]))
    parse_newc(cpio, os.path.join(out, "cpio"))

if __name__ == "__main__":
    main()
