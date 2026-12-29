#!/usr/bin/env python3
"""B05-08 (PTZOptics Move SE 20X, V60SS_F63.HI_V9.1.44) - read-only unpacker.

Layout of the vendor image:
  <fw>                               ZIP (stored)      -> dev/{MBOOT,RECOVER,rootfs-recovery.img_s,
                                                         compatible_version_flag}, userdata/upgrade.img
  userdata/upgrade.img                ZIP               -> dev/{KERNEL,SBOOT,rootfs.img_s,miservice.img_s},
                                                         userdata/{customer.img_s,data_ext.img_s,hsi/...}
  *_img_s                             Android sparse v1  -> raw ext4 (expanded here, stdlib only)
  ext4                                -> files via `debugfs -R "rdump / <dir>"` (host tool, read-only)

Usage:
  python3 -I unpack.py all  <firmware.img> <workdir>      # everything, for static checks and QEMU
  python3 -I unpack.py sparse <file.img_s> <out.img>
Only Python stdlib is used for ZIP + sparse; the firmware is never modified.
"""
import argparse
import hashlib
import posixpath
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

SPARSE_MAGIC = 0xED26FF3A
RAW, FILL, DONT_CARE, CRC32 = 0xCAC1, 0xCAC2, 0xCAC3, 0xCAC4


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def safe_extract(zf, dest):
    """Extract a ZIP, refusing absolute / '..' member names (zip-slip guard)."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for info in zf.infolist():
        name = info.filename
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name or name.startswith("/"):
            raise SystemExit(f"refusing suspicious ZIP member {name!r}")
        zf.extract(info, dest)
        mode = (info.external_attr >> 16) & 0o777
        if mode and not info.is_dir():
            try:
                (dest / name).chmod(mode | 0o600)
            except OSError:
                pass


def sparse_to_raw(src, dst):
    """Android sparse image v1 -> raw. Returns (bytes, chunks, block_size)."""
    src, dst = Path(src), Path(dst)
    with src.open("rb") as r, dst.open("wb") as w:
        magic, major, minor, hdr_sz, chunk_hdr_sz, blk, total_blks, total_chunks, _sum = struct.unpack(
            "<I4H4I", r.read(28))
        if magic != SPARSE_MAGIC or major != 1 or hdr_sz < 28 or chunk_hdr_sz < 12 or not 0 < blk <= 65536:
            raise SystemExit(f"{src}: not an Android sparse v1 image")
        if total_blks * blk > 1 << 30:
            raise SystemExit(f"{src}: implausible size {total_blks * blk}")
        r.seek(hdr_sz)
        for _ in range(total_chunks):
            hdr = r.read(chunk_hdr_sz)
            if len(hdr) < chunk_hdr_sz:
                raise SystemExit(f"{src}: truncated chunk header")
            kind, _res, chunk_blks, total_sz = struct.unpack("<HHII", hdr[:12])
            size = chunk_blks * blk
            if w.tell() + size > total_blks * blk:
                raise SystemExit(f"{src}: chunk overflows image")
            if kind == RAW:
                if total_sz != chunk_hdr_sz + size:
                    raise SystemExit(f"{src}: RAW chunk bad total_sz")
                data = r.read(size)
                if len(data) != size:
                    raise SystemExit(f"{src}: truncated RAW chunk")
                w.write(data)
            elif kind == FILL:
                if total_sz != chunk_hdr_sz + 4:
                    raise SystemExit(f"{src}: FILL chunk bad total_sz")
                value = r.read(4)
                w.write(value * chunk_blks * (blk // 4))
            elif kind == DONT_CARE:
                if total_sz != chunk_hdr_sz:
                    raise SystemExit(f"{src}: DONT_CARE chunk bad total_sz")
                w.seek(size, 1)
            elif kind == CRC32:
                r.read(4)
            else:
                raise SystemExit(f"{src}: unknown chunk type {kind:#x}")
        if w.tell() != total_blks * blk:
            raise SystemExit(f"{src}: expanded {w.tell()} != {total_blks * blk}")
    return total_blks * blk, total_chunks, blk


def rdump(img, dest, debugfs="debugfs"):
    """Extract an ext4 image with debugfs (works unprivileged; it warns about owners)."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    res = subprocess.run([debugfs, "-R", f"rdump / {dest}", str(img)],
                         capture_output=True, text=True, errors="replace")
    bad = [ln for ln in (res.stdout + res.stderr).splitlines()
           if "while changing ownership" not in ln and ln.strip() and not ln.startswith("debugfs ")]
    if res.returncode != 0 or not any(dest.iterdir()):
        sys.stderr.write(res.stdout[-2000:] + res.stderr[-2000:])
        raise SystemExit(f"debugfs rdump failed for {img} (rc={res.returncode})")
    for ln in bad[:40]:
        sys.stderr.write(f"  debugfs: {ln}\n")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("all")
    a.add_argument("firmware")
    a.add_argument("workdir")
    s = sub.add_parser("sparse")
    s.add_argument("src")
    s.add_argument("dst")
    args = ap.parse_args()

    if args.cmd == "sparse":
        print(sparse_to_raw(args.src, args.dst))
        return

    fw, work = Path(args.firmware), Path(args.workdir)
    if (work / "pkg").exists():
        raise SystemExit(f"{work}/pkg exists - pass a fresh workdir")
    work.mkdir(parents=True, exist_ok=True)
    print("sha256", sha256_file(fw), fw.name, fw.stat().st_size, "bytes")
    with zipfile.ZipFile(fw) as zf:
        safe_extract(zf, work / "pkg")
    inner = work / "pkg/userdata/upgrade.img"
    with zipfile.ZipFile(inner) as zf:
        safe_extract(zf, work / "upgrade")
        names = zf.namelist()
    print("upgrade.img members:", len(names))
    for n in names:
        print("  ", n)

    parts = {  # raw name -> sparse member (paths relative to work/)
        "rootfs-recovery": "pkg/dev/rootfs-recovery.img_s",
        "rootfs": "upgrade/dev/rootfs.img_s",
        "miservice": "upgrade/dev/miservice.img_s",
        "customer": "upgrade/userdata/customer.img_s",
        "data_ext": "upgrade/userdata/data_ext.img_s",
    }
    for name, member in parts.items():
        size, chunks, blk = sparse_to_raw(work / member, work / f"{name}.img")
        print(f"{member}: {size} bytes, {chunks} chunks, block {blk}")
        rdump(work / f"{name}.img", work / name)
    print("done:", sorted(p.name for p in work.iterdir()))


if __name__ == "__main__":
    main()
