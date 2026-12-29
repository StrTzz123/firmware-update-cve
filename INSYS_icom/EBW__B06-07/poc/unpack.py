#!/usr/bin/env python3
"""Unpack INSYS icom EBW 2.12.22 update package with the Python standard library only.

usage: python3 -I unpack.py <Update_EBW_...zip> <outdir>

  <outdir>/zip/            files extracted from the zip
  <outdir>/ebw.cpio        newc initramfs embedded in system_EBW_2.12.22 (main rootfs)
  <outdir>/ebw/            the same initramfs, extracted
  <outdir>/lte.cpio        initramfs embedded in system_EBW_L_2.12.22
  <outdir>/Monitoring_payload.bin   Monitoring_2.6.3 without the 64-byte uImage header

Layout (verified on the real sample):
  zip -> system_EBW_2.12.22 = 64-byte U-Boot legacy uImage header + gzip(kernel zImage)
        zImage = ARM Linux 3.4.108 with an XZ-compressed newc cpio archive at 0x3409BC
  data_EBW_2.12.22 = uImage header + squashfs (not unpacked here; use unsquashfs -o 64)
"""
import gzip
import hashlib
import io
import lzma
import os
import stat
import sys
import zipfile
import zlib

UIMAGE_MAGIC = 0x27051956


def uimage_crcs(blob):
    """This vendor's mkimage uses the old PPCBoot/U-Boot 1.x header order:
       magic@0, hcrc@4, time@8, size@12, load@16, ep@20, dcrc@24, os/arch/type/comp@28..31,
       name@32..59, zero@60..63.  hcrc = CRC32 over the 64 header bytes with hcrc zeroed;
       dcrc = CRC32 over the payload.  Both are plain (keyless) CRC32."""
    tmp = bytearray(blob[:64])
    tmp[4:8] = b"\0" * 4
    return zlib.crc32(tmp), zlib.crc32(blob[64:])


def fix_uimage_crcs(blob):
    """Return the image with hcrc/dcrc recomputed (what an attacker does after editing bytes)."""
    out = bytearray(blob)
    out[4:8] = b"\0" * 4
    out[12:16] = (len(blob) - 64).to_bytes(4, "big")
    out[24:28] = zlib.crc32(blob[64:]).to_bytes(4, "big")
    out[4:8] = zlib.crc32(out[:64]).to_bytes(4, "big")
    return bytes(out)


def parse_uimage(blob, name):
    assert int.from_bytes(blob[0:4], "big") == UIMAGE_MAGIC, "uImage magic"
    be = lambda a, b: int.from_bytes(blob[a:b], "big")
    hdr = {
        "magic": blob[0:4].hex(),
        "hcrc": blob[4:8].hex(),
        "time": be(8, 12),
        "size": be(12, 16),
        "load": hex(be(16, 20)),
        "ep": hex(be(20, 24)),
        "dcrc": blob[24:28].hex(),
        "os": blob[28],
        "arch": blob[29],
        "type": blob[30],
        "comp": blob[31],
        "name": blob[32:64].rstrip(b"\0").decode("latin1"),
    }
    hcrc, dcrc = uimage_crcs(blob)
    print(f"{name}: uImage name={hdr['name']!r} size={hdr['size']} load={hdr['load']} "
          f"ep={hdr['ep']} hcrc={hdr['hcrc']} (recomputed {hcrc:08x}) dcrc={hdr['dcrc']} "
          f"(recomputed {dcrc:08x}) payload_len={len(blob) - 64}")
    assert hdr["hcrc"] == f"{hcrc:08x}" and hdr["dcrc"] == f"{dcrc:08x}", "CRC mismatch"
    return hdr


def extract_cpio(data, dest):
    """newc (070701) cpio extractor; returns (entries, bytes_consumed)."""
    off = 0
    ino_seen = {}
    n = 0
    while off + 110 <= len(data):
        assert data[off:off + 6] in (b"070701", b"070702"), f"bad cpio magic at {off:#x}"
        f = [int(data[off + 6 + i * 8:off + 14 + i * 8], 16) for i in range(13)]
        mode, filesize, namesize = f[1], f[6], f[11]
        name = data[off + 110:off + 110 + namesize - 1].decode("latin1")
        off = (off + 110 + namesize + 3) & ~3
        filedata = data[off:off + filesize]
        off = (off + filesize + 3) & ~3
        if name == "TRAILER!!!":
            break
        n += 1
        parts = [p for p in name.split("/") if p not in ("", ".")]
        if not parts or ".." in parts:
            continue
        path = os.path.join(dest, *parts)
        ino = (f[0], f[3] if len(f) > 3 else 0, filesize)
        mtype = mode & 0o170000
        if mtype == stat.S_IFDIR:
            os.makedirs(path, exist_ok=True)
        elif mtype == stat.S_IFLNK:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.lexists(path):
                os.unlink(path)
            os.symlink(filedata.rstrip(b"\0").decode("latin1"), path)
        elif mtype == stat.S_IFREG:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if ino in ino_seen and filesize:
                if os.path.lexists(path):
                    os.unlink(path)
                os.link(ino_seen[ino], path)
            else:
                with open(path, "wb") as fh:
                    fh.write(filedata)
                os.chmod(path, mode & 0o7777)
                if f[3] > 1:
                    ino_seen[ino] = path
        else:
            pass  # device nodes / fifos / sockets are not created
    return n, off


def main():
    zpath, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    with open(zpath, "rb") as fh:
        blob = fh.read()
    print("sha256", hashlib.sha256(blob).hexdigest())
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        for zi in zf.infolist():
            data = zf.read(zi)
            p = os.path.join(out, "zip", zi.filename)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as fh:
                fh.write(data)
            print(f"zip: {zi.filename:55s} {len(data):9d} md5={hashlib.md5(data).hexdigest()}")
    for member, flavor in (("system_EBW_2.12.22", "ebw"), ("system_EBW_L_2.12.22", "lte")):
        image = open(os.path.join(out, "zip", member), "rb").read()
        parse_uimage(image, member)
        raw = image[64:]
        dcrc = zlib.crc32(raw)
        kernel = gzip.decompress(raw)
        with open(os.path.join(out, flavor + ".Image"), "wb") as fh:
            fh.write(kernel)
        pos = 0
        found = None
        while True:
            pos = kernel.find(b"\xfd7zXZ\x00", pos)
            if pos < 0:
                break
            try:
                arc = lzma.LZMADecompressor().decompress(kernel[pos:])
            except lzma.LZMAError:
                arc = None
            if arc and arc.startswith(b"070701"):
                found = (pos, arc)
                break
            pos += 1
        assert found, "no XZ newc archive found"
        cpos, arc = found
        with open(os.path.join(out, flavor + ".cpio"), "wb") as fh:
            fh.write(arc)
        dest = os.path.join(out, flavor)
        os.makedirs(dest, exist_ok=True)
        n, used = extract_cpio(arc, dest)
        print(f"{member}: gunzipped kernel {len(kernel)} bytes; XZ newc archive at "
              f"{cpos:#x} ({cpos}), cpio length {len(arc)}, entries {n}, consumed {used} -> {dest}")
    mon = open(os.path.join(out, "zip", "Monitoring_2.6.3"), "rb").read()
    parse_uimage(mon, "Monitoring_2.6.3")
    with open(os.path.join(out, "Monitoring_payload.bin"), "wb") as fh:
        fh.write(mon[64:])
    print("Monitoring payload starts with:", mon[64:80])


if __name__ == "__main__":
    main()
