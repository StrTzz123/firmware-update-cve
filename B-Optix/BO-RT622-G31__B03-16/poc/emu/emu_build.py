#!/usr/bin/env python3
"""Build the QEMU virt boot pieces for the B03-16 guest (lab scratch only).

Re-uses the recipe recorded in emulation_evidence/ (Codex pass): Debian bookworm arm64
netboot kernel + 9 virtio/net modules from its initrd, vendor rootfs packed as a newc
initramfs, vendor FIT model name patched into the QEMU virt DTB root 'model' so that the
vendor board_detect derives board_name=bo-rt622-g31.

usage: python3 -I emu_build.py <rootfs_dir> <vendor_fit_kernel> <debian_linux> <debian_initrd.gz> <lab_scripts_dir> <out_dir>
"""
import ctypes
import gzip
import struct
import subprocess
import sys
import zlib
from pathlib import Path

rootfs, fit, linux, initrd, labdir, out = [Path(p) for p in sys.argv[1:7]]
out.mkdir(parents=True, exist_ok=True)


def fdt_props(buf):
    """Yield (path, key, value, value_pos) of a flattened device tree."""
    magic, size, off_struct, off_strings = struct.unpack_from(">4I", buf)
    assert magic == 0xD00DFEED and size <= len(buf)
    path = []
    i = off_struct
    while i < size:
        tag, = struct.unpack_from(">I", buf, i)
        i += 4
        if tag == 1:
            end = buf.index(0, i)
            path.append(buf[i:end].decode())
            i = (end + 4) & ~3
        elif tag == 2:
            path.pop()
        elif tag == 3:
            length, n = struct.unpack_from(">II", buf, i)
            i += 8
            key = buf[off_strings + n:buf.index(0, off_strings + n)].decode()
            yield "/".join(path), key, bytes(buf[i:i + length]), i
            i = (i + length + 3) & ~3
        elif tag == 4:
            continue
        elif tag == 9:
            return
        else:
            raise ValueError(tag)


# 1. model name from the vendor FIT
table = {}
for p, k, v, pos in fdt_props(fit.read_bytes()):
    table[p, k] = v
fdt_raw = table["/images/fdt@1", "data"]
model = None
for p, k, v, pos in fdt_props(fdt_raw):
    if not p and k == "model":
        model = v
assert model, "no model in FIT fdt"
(out / "model").write_bytes(model)
print("vendor FIT model:", model)

# 2. kernel modules from the Debian initrd (newc parser)
mods = {}
raw = gzip.decompress(initrd.read_bytes())
i = 0
wanted = ("virtio_mmio", "virtio_console", "virtio-rng", "failover", "net_failover", "virtio_net", "llc", "stp", "bridge")
while i + 110 <= len(raw):
    if raw[i:i + 6] != b"070701":
        break
    f = [int(raw[i + 6 + 8 * n:i + 14 + 8 * n], 16) for n in range(13)]
    namesize, filesize = f[11], f[6]
    name = raw[i + 110:i + 110 + namesize - 1].decode()
    data_off = (i + 110 + namesize + 3) & ~3
    data = raw[data_off:data_off + filesize]
    i = (data_off + filesize + 3) & ~3
    if name == "TRAILER!!!":
        break
    if filesize and name.endswith(".ko"):
        stem = name.rsplit("/", 1)[-1][:-3]
        if stem in wanted:
            mods[stem] = data
assert set(mods) == set(wanted), (set(wanted) - set(mods))
kver = "6.1.0-50-arm64"
print("modules:", sorted(mods))

# 3. initramfs (newc), symlinks not followed, ids 0/0
ino = 0
cpio = out / "virt.cpio"
lab_files = sorted(p for p in labdir.iterdir() if p.is_file())


def add(f, path, mode, data=b"", major=0, minor=0, mtime=0):
    global ino
    ino += 1
    name = path.encode() + b"\0"
    nums = [ino, mode, 0, 0, 2 if mode & 0o170000 == 0o040000 else 1, mtime, len(data), 0, 0, major, minor, len(name), 0]
    f.write(b"070701" + "".join("%08x" % n for n in nums).encode() + name)
    f.write(b"\0" * (-f.tell() % 4))
    f.write(data)
    f.write(b"\0" * (-f.tell() % 4))


import os
import stat

count = 0


def tree(p):
    global count
    for item in sorted(p.iterdir()):
        rel = str(item.relative_to(rootfs))
        s = item.lstat()
        if stat.S_ISLNK(s.st_mode):
            data = os.fsencode(os.readlink(item))
        elif stat.S_ISDIR(s.st_mode):
            data = b""
        elif stat.S_ISREG(s.st_mode):
            data = item.read_bytes()
        else:
            raise ValueError(rel)
        add(cpio_f, rel, s.st_mode, data, mtime=int(s.st_mtime))
        count += 1
        if stat.S_ISDIR(s.st_mode):
            tree(item)


with cpio.open("wb") as cpio_f:
    tree(rootfs)
    print("vendor nodes:", count)
    add(cpio_f, "dev/console", stat.S_IFCHR | 0o600, major=5, minor=1)
    add(cpio_f, "dev/null", stat.S_IFCHR | 0o666, major=1, minor=3)
    add(cpio_f, "lib/modules/" + kver, stat.S_IFDIR | 0o755)
    add(cpio_f, "lab", stat.S_IFDIR | 0o755)
    for p in lab_files:
        add(cpio_f, "lab/" + p.name, stat.S_IFREG | 0o755, p.read_bytes())
    for stem, data in mods.items():
        add(cpio_f, "lib/modules/%s/%s.ko" % (kver, stem), stat.S_IFREG | 0o644, data)
    add(cpio_f, "TRAILER!!!", 0)
    cpio_f.write(b"\0" * (-cpio_f.tell() % 512))
print("initramfs bytes:", cpio.stat().st_size)

# 4. DTB: dump QEMU's virt DTB, set root model, repack with libfdt
rawdtb = out / "virt.raw.dtb"
if rawdtb.exists():
    rawdtb.unlink()
subprocess.run(["qemu-system-aarch64", "-M", "virt,dumpdtb=%s" % rawdtb, "-cpu", "cortex-a53", "-smp", "2", "-m", "1024",
                "-accel", "tcg", "-nodefaults", "-no-reboot", "-display", "none", "-monitor", "none", "-nic", "none",
                "-kernel", str(linux), "-initrd", str(cpio), "-serial", "null"],
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
buf = bytearray(rawdtb.read_bytes())
hit = False
for p, k, v, pos in fdt_props(buf):
    if not p and k == "model":
        print("QEMU model:", v, "=>", model)
        assert len(model) <= len(v)
        buf[pos:pos + len(v)] = model.rstrip(b"\0").ljust(len(v), b"\0")
        hit = True
        break
assert hit
lib = None
for cand in ("libfdt.so.1", "libfdt.so", "/usr/lib/x86_64-linux-gnu/libfdt.so.1", str(Path.home() / ".conda/envs/iotverify/lib/libfdt.so.1")):
    try:
        lib = ctypes.CDLL(cand)
        break
    except OSError:
        continue
assert lib, "libfdt not found"
raw = ctypes.create_string_buffer(bytes(buf))
assert lib.fdt_pack(raw) == 0
size = struct.unpack_from(">I", raw, 4)[0]
(out / "board.dtb").write_bytes(raw.raw[:size])
print("packed FDT", len(buf), "->", size)
print("build OK")
