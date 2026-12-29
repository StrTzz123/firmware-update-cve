#!/usr/bin/env python3
"""Read the bzImage's built-in kernel and its built-in initramfs without executing either.

usage: python3 -I extract_initramfs.py <bzImage> <outdir>

Writes <outdir>/vmlinux (decompressed ELF) and <outdir>/initramfs.cpio (the newc archive that
carries /init and init.cfg) and prints the kernel config options relevant to integrity checking.
Python 3.11 stdlib only.
"""
import re
import struct
import sys
import zlib
from pathlib import Path

bz = Path(sys.argv[1]).read_bytes()
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)

assert bz[510:512] == b"\x55\xaa", "not a boot image"
setup_sects = bz[497] or 4
payload_off = struct.unpack_from("<I", bz, 0x248)[0]   # setup_header.payload_offset
start = (setup_sects + 1) * 512 + payload_off
print("bzImage bytes          :", len(bz))
print("setup_sects            :", setup_sects)
print("gzip payload offset    : 0x%X" % start)
print("gzip magic             :", bz[start:start + 3].hex())

vmlinux = zlib.decompress(bz[start:], 31)
assert vmlinux.startswith(b"\x7fELf".replace(b"f", b"F"))
(out / "vmlinux").write_bytes(vmlinux)
print("vmlinux bytes          :", len(vmlinux))

# Embedded kernel config (CONFIG_IKCONFIG) if present.
if b"IKCFG_ST" in vmlinux:
    conf = zlib.decompress(vmlinux[vmlinux.index(b"IKCFG_ST") + 8:], 31).decode()
    wanted = ("X86_64", "BLK_DEV_INITRD", "SQUASHFS", "SQUASHFS_ZSTD", "OVERLAY_FS", "EXT4_FS",
              "SERIAL_8250_CONSOLE", "IGB", "DM_VERITY", "SECURITY_LOCKDOWN_LSM",
              "UEFI_SECURE_BOOT_SIG_ENFORCE", "MODULE_SIG_FORCE", "PE_FILE_SIGNATURE_VERIFICATION",
              "INTEGRITY", "LOAD_UEFI_KEYS", "BTRFS")
    for line in conf.splitlines():
        m = re.match(r"(CONFIG_([A-Z0-9_]+)=(y|n|m)|# CONFIG_([A-Z0-9_]+) is not set)", line)
        if m and (m.group(2) or m.group(4)) in wanted:
            print("kernel config          :", line)

# The built-in initramfs is a gzip member inside vmlinux whose plaintext is a newc cpio
# archive containing init.cfg.
found = False
for m in re.finditer(b"\x1f\x8b\x08", vmlinux):
    try:
        cpio = zlib.decompress(vmlinux[m.start():], 31)
    except zlib.error:
        continue
    if cpio.startswith(b"070701") and b"init.cfg\x00" in cpio:
        (out / "initramfs.cpio").write_bytes(cpio)
        print("initramfs in vmlinux   : offset 0x%X, %d bytes" % (m.start(), len(cpio)))
        found = True
        break
if not found:
    print("initramfs in vmlinux   : not found")
    sys.exit(1)

# List the archive members (newc format, 8-byte hex fields).
names = []
off = 0
while off + 110 <= len(cpio):
    hdr = cpio[off:off + 110]
    if hdr[:6] != b"070701":
        break
    fld = lambda i: int(hdr[6 + 8 * i:6 + 8 * (i + 1)], 16)
    namesize, filesize = fld(11), fld(6)
    name = cpio[off + 110:off + 110 + namesize - 1].decode("utf-8", "replace")
    if name == "TRAILER!!!":
        break
    names.append("%7d  %s" % (filesize, name))
    off += 110 + namesize + filesize
    off = (off + 3) & ~3
print("initramfs members      : %d" % len(names))
for n in names:
    print("   ", n)
