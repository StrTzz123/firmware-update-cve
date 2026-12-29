#!/usr/bin/env python3
"""Build the guest initramfs for the DIR-1260 (B15-10) QEMU run (unprivileged, no root needed).

The vendor SquashFS tree is repacked verbatim (regular files, symlinks, directories, plus the
137 char/block device nodes taken from the SquashFS listing, because a normal user cannot create
them). /lab/ holds the lab shell, the Debian static BusyBox and the matching Malta kernel modules.
This is the recipe recorded by Codex in emulation_evidence/ (pack.py), parametrised.

usage: build_initrd.py --rootfs DIR --modules DIR --busybox FILE --mii FILE --pcnet32 FILE
                       --lab DIR --out FILE.cpio.gz [--extra NAME=FILE ...]
"""
import argparse
import gzip
import os
import stat

MODS = """net/llc/llc net/802/stp net/802/mrp net/802/garp net/8021q/8021q net/bridge/bridge net/bridge/br_netfilter
crypto/crc32c_generic lib/libcrc32c net/ipv4/netfilter/nf_defrag_ipv4 net/ipv6/netfilter/nf_defrag_ipv6 net/netfilter/nf_conntrack
net/netfilter/x_tables net/ipv4/netfilter/ip_tables net/netfilter/nf_nat net/ipv4/netfilter/nf_nat_ipv4 net/ipv4/netfilter/iptable_nat net/ipv4/netfilter/iptable_filter
drivers/net/dummy""".split()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--nodes", required=True, help="text file with the original SquashFS listing (unsquashfs -lln)")
    ap.add_argument("--modules", required=True)
    ap.add_argument("--busybox", required=True)
    ap.add_argument("--mii", required=True)
    ap.add_argument("--pcnet32", required=True)
    ap.add_argument("--lab", required=True, help="directory with init, setup.sh (copied to /lab/)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--extra", action="append", default=[], help="NAME=FILE, stored as /lab/NAME")
    a = ap.parse_args()
    root = a.rootfs
    ino = [0]
    count = {"vendor": 0, "nodes": 0, "lab": 0}

    def entry(f, name, mode, data=b"", major=0, minor=0):
        ino[0] += 1
        key = os.fsencode(name) + b"\x00"
        fields = (ino[0], mode, 0, 0, 1, 0, len(data), 0, 0, major, minor, len(key), 0)
        h = b"070701" + b"".join(b"%08x" % n for n in fields) + key
        f.write(h + b"\x00" * (-len(h) % 4))
        f.write(data + b"\x00" * (-len(data) % 4))

    def tree(f, folder):
        for path in sorted(folder.iterdir()):
            mode = path.lstat().st_mode
            name = path.relative_to(root).as_posix()
            if stat.S_ISLNK(mode):
                entry(f, name, mode, os.fsencode(os.readlink(path)))
            elif stat.S_ISDIR(mode):
                entry(f, name, mode)
                tree(f, path)
            elif stat.S_ISREG(mode):
                entry(f, name, mode, path.read_bytes())
            else:
                raise ValueError(name)
            count["vendor"] += 1

    with gzip.GzipFile(a.out, "wb", compresslevel=1, mtime=0) as f:
        tree(f, __import__("pathlib").Path(root))
        import re
        for line in open(a.nodes, encoding="latin1"):
            m = re.match(r"^([cb])([rwx-]{9})\s+0/0\s+(\d+),\s*(\d+)\s+\S+\s+\S+\s+squashfs-root/(dev/\S+)$", line.rstrip("\n"))
            if m:
                kind, perm, maj, minor, name = m.groups()
                mode = (stat.S_IFCHR if kind == "c" else stat.S_IFBLK) | int("".join("0" if x == "-" else "1" for x in perm), 2)
                entry(f, name, mode, b"", int(maj), int(minor))
                count["nodes"] += 1
        assert count["nodes"] == 137, count["nodes"]
        entry(f, "lab", 0o40755)
        for n, src in (("mii.ko", a.mii), ("pcnet32.ko", a.pcnet32)):
            entry(f, "lab/" + n, 0o100644, open(src, "rb").read())
            count["lab"] += 1
        for name in MODS:
            entry(f, "lab/%s.ko" % os.path.basename(name), 0o100644, open(os.path.join(a.modules, name + ".ko"), "rb").read())
            count["lab"] += 1
        entry(f, "lab/modules", 0o100644, (" ".join(os.path.basename(m) + ".ko" for m in MODS) + "\n").encode())
        entry(f, "lab/busybox", 0o100755, open(a.busybox, "rb").read())
        for n in ("init", "setup.sh"):
            entry(f, "lab/" + n, 0o100755, open(os.path.join(a.lab, n), "rb").read())
        for spec in a.extra:
            name, path = spec.split("=", 1)
            entry(f, "lab/" + name, 0o100644, open(path, "rb").read())
            count["lab"] += 1
        entry(f, "TRAILER!!!", 0)
    print("vendor entries %d, original device nodes %d, lab files %d, cpio entries %d -> %s" % (
        count["vendor"], count["nodes"], count["lab"] + 6, ino[0], a.out))


if __name__ == "__main__":
    main()
