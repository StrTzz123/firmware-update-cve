#!/usr/bin/env python3
"""Unpack TRENDnet TEG-3102WS firmware FW_TEG-3102WS_fw_v1.00.14.zip with the Python
standard library only (read-only on the sample; writes into --out).

Layers (all offsets relative to their own layer):
  L0 zip                  -> TEG-3102WS_fw_v1.00.14.imag
  L1 .imag  = 64 B CreateImage header (big-endian) + GNU tar
  L2 tar    -> image/series_vmlinux.bix, image/iss_*.sh, supportlist.txt, ...
  L3 .bix   = 64 B header + LZMA (alone) -> vmlinux (Linux 3.18.24, MIPS32 BE)
  L4 vmlinux@0x41A8E8 = gzip stream -> newc CPIO initramfs (the vendor rootfs)

Usage: python3 -I unpack_fw.py <firmware.zip> --out <empty_dir>
"""
import argparse, hashlib, io, json, lzma, os, stat, struct, sys, tarfile, zipfile, zlib

CPIO_OFF = 0x41A8E8


def be(data, off, n):
    return int.from_bytes(data[off:off + n], "big")


def parse_cpio(blob):
    """Parse newc CPIO -> list of dict entries (name, mode, nlink, data)."""
    entries, pos = [], 0
    while pos + 110 <= len(blob):
        if blob[pos:pos + 6] not in (b"070701", b"070702"):
            raise ValueError("bad cpio magic at 0x%x" % pos)
        f = [int(blob[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
        mode, nlink, filesize, namesize = f[1], f[4], f[6], f[11]
        name = blob[pos + 110:pos + 110 + namesize - 1].decode("latin1")
        data_off = (pos + 110 + namesize + 3) & ~3
        data = blob[data_off:data_off + filesize]
        end = (data_off + filesize + 3) & ~3
        if name == "TRAILER!!!":
            break
        entries.append({"name": name, "mode": mode, "nlink": nlink, "ino": f[0],
                        "uid": f[2], "gid": f[3], "size": filesize,
                        "rdev": (f[9], f[10]), "data": data})
        pos = end
    return entries


def extract(entries, root):
    """Write regular files / dirs / symlinks under root. Device nodes are skipped.
    Absolute symlink targets are re-based below root so nothing can escape."""
    kinds, skipped, links = {}, [], []
    groups = {}
    for e in entries:
        m = e["mode"] & 0o170000
        if m == 0o100000 and e["nlink"] > 1:
            g = groups.setdefault((e["ino"], e["nlink"]), {"names": [], "data": None})
            g["names"].append(e["name"])
            if e["size"]:
                g["data"] = e["data"]
    def safe(name):
        p = os.path.normpath(name.lstrip("/"))
        if p.startswith(".."):
            raise ValueError("escaping path " + name)
        return os.path.join(root, p)
    for e in entries:
        m, name, p = e["mode"] & 0o170000, e["name"], safe(e["name"])
        kind = {0o040000: "dir", 0o100000: "file", 0o120000: "symlink", 0o020000: "chardev",
                0o060000: "blockdev", 0o010000: "fifo", 0o140000: "socket"}.get(m, "other")
        kinds[kind] = kinds.get(kind, 0) + 1
        if kind == "dir":
            os.makedirs(p, exist_ok=True)
        elif kind == "file":
            os.makedirs(os.path.dirname(p), exist_ok=True)
            data = e["data"]
            if e["nlink"] > 1:
                data = groups[(e["ino"], e["nlink"])]["data"] or data
            if os.path.islink(p) or os.path.exists(p):
                os.unlink(p)
            with open(p, "wb") as fh:
                fh.write(data)
            os.chmod(p, e["mode"] & 0o7777 or 0o644)
        elif kind == "symlink":
            # some entries carry a trailing NUL inside the link data
            target = e["data"].split(b"\0")[0].decode("latin1")
            if target.startswith("/"):
                # re-base: /lib/x -> relative link to <root>/lib/x
                new = os.path.normpath(os.path.join(root, target.lstrip("/")))
                if not new.startswith(os.path.abspath(root) + os.sep):
                    skipped.append((name, "symlink-escape " + target)); continue
                target = os.path.relpath(new, os.path.dirname(p))
                links.append((name, e["data"].decode("latin1"), target))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if os.path.lexists(p):
                os.unlink(p)
            os.symlink(target, p)
        else:
            skipped.append((name, kind))
    return kinds, skipped, links


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("firmware")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    info = {}
    raw = open(a.firmware, "rb").read()
    info["zip_sha256"] = hashlib.sha256(raw).hexdigest()
    zf = zipfile.ZipFile(io.BytesIO(raw))
    info["zip_members"] = [{"name": i.filename, "size": i.file_size} for i in zf.infolist()]
    for i in zf.infolist():
        if not i.filename.endswith(".imag"):
            zf.extract(i, os.path.join(out, "zip"))
    imag = [i for i in zf.infolist() if i.filename.endswith(".imag")][0]
    img = zf.read(imag)
    info["imag"] = {"name": imag.filename, "size": len(img), "sha256": hashlib.sha256(img).hexdigest()}
    hdr = img[:64]
    info["imag_header"] = {
        "raw": hdr.hex(), "magic": hex(be(hdr, 0, 4)), "hdr_crc": hex(be(hdr, 4, 4)),
        "date_hex": hdr[8:12].hex(), "filesize": hex(be(hdr, 12, 4)),
        "company": hdr[0x10:0x18].split(b"\0")[0].decode("latin1"),
        "data_crc": hex(be(hdr, 0x18, 4)), "version": "%d.%02d.%d" % (hdr[0x1c], hdr[0x1d], hdr[0x1e]),
        "module": hdr[0x20:0x38].split(b"\0")[0].decode("latin1")}
    inner = os.path.join(out, "inner")
    with tarfile.open(fileobj=io.BytesIO(img[64:])) as tf:
        info["tar_members"] = [{"name": m.name, "size": m.size} for m in tf.getmembers()]
        tf.extractall(inner, filter="data")
    bix = open(os.path.join(inner, "image", "series_vmlinux.bix"), "rb").read()
    bh = bix[:64]
    info["bix_header"] = {"raw": bh.hex(), "w04": bh[4:8].hex(), "w0c": hex(be(bh, 0x0c, 4)),
                          "load": hex(be(bh, 0x10, 4)), "entry": hex(be(bh, 0x14, 4)),
                          "w18": bh[0x18:0x1c].hex(), "module": bh[0x20:0x30].split(b"\0")[0].decode("latin1")}
    vm = lzma.decompress(bix[64:], format=lzma.FORMAT_ALONE)
    with open(os.path.join(out, "vmlinux.raw"), "wb") as fh:
        fh.write(vm)
    d = zlib.decompressobj(31)
    cpio = d.decompress(vm[CPIO_OFF:])
    info["vmlinux"] = {"size": len(vm), "cpio_offset": hex(CPIO_OFF), "cpio_size": len(cpio),
                       "cpio_sha256": hashlib.sha256(cpio).hexdigest(), "gzip_eof": d.eof}
    with open(os.path.join(out, "init.cpio"), "wb") as fh:
        fh.write(cpio)
    entries = parse_cpio(cpio)
    kinds, skipped, links = extract(entries, os.path.join(out, "rootfs"))
    info["cpio_entries"] = len(entries)
    info["entry_kinds"] = kinds
    info["skipped"] = [s[0] for s in skipped]
    info["absolute_symlinks_rebased"] = links
    with open(os.path.join(out, "unpack_info.json"), "w") as fh:
        json.dump(info, fh, indent=1)
    print(json.dumps({k: v for k, v in info.items() if k not in ("skipped", "absolute_symlinks_rebased")}, indent=1))
    print("skipped:", len(skipped), "absolute symlinks rebased:", len(links))


if __name__ == "__main__":
    sys.exit(main())
