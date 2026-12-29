#!/usr/bin/env bash
# Build the RAM root (initramfs) of the QEMU-virt lab for the Silex AP-703W6 E model.
# Base: the verified pass5 recipe of the Codex emulation pass (report_dir/emulation_evidence/:
# guest-init, guest-watch, board-late, board-wired).  Added here: /lab/poc/* (test images) and
# /lab/pocwatch (in-guest PoC driver), started through /lab/prepare.
# usage: bash build_vm.sh <evidence_dir> <workdir> <forged.bin> <badsum.bin>
#   <workdir> already holds: extract/rootfs, extract/ubi/, debian/linux, initrd/ (see extract.sh,
#   fetch_kernel.sh).  Output: <workdir>/guest.cpio
set -euo pipefail
umask 022
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
EV=$1; W=$2; FORGED=$3; BADSUM=$4
here=$(cd "$(dirname "$0")" && pwd)
cd "$W"
test -f debian/linux && test -f initrd/bin/busybox
test -f "$FORGED" && test -f "$BADSUM"

# 1) vendor rootfs with its original permissions (becomes the RAM root of the VM)
if [ ! -d system ]; then
  mkdir system
  rc=0
  (umask 000; unsquashfs -processors 3 -no-progress -d system extract/ubi/*/*-ubi_rootfs.ubifs >unsquash-system.log 2>&1) || rc=$?
  echo "unsquashfs(system) exit=$rc (2 = only /dev/console could not be created; it is added to the cpio below)"
  command grep -E 'dev/console|No such|Failure' unsquash-system.log || true
fi
# the vendor tree must really be there (the unsquashfs exit code alone is not conclusive)
for f in init sbin/init usr/sbin/sxcgi usr/sbin/sxfirmparse usr/lib/libsxsys.so.2.0 usr/sbin/lighttpd \
         etc/init.d/firmware etc/shadow etc/default/AP-703W6_Em_default.conf; do
  test -e "system/$f" || { echo "vendor rootfs incomplete: system/$f missing" >&2; exit 1; }
done

# 2) lab directory (Debian loader/busybox only load the modules; everything else is vendor code)
lab=system/lab
rm -rf -- "${W:?}/system/lab"
mkdir -p "$lab"
cp initrd/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1 initrd/lib/aarch64-linux-gnu/libc.so.6 "$lab/"
cp initrd/bin/busybox "$lab/"
for m in virtio_mmio virtio_console virtio-rng failover net_failover virtio_net llc stp bridge mrp garp 8021q mtd; do
  cp "$(find initrd/lib/modules -name "$m.ko" -type f -print -quit)" "$lab/"
done
# Stand-in for the NAND partition table (QEMU virt has no NAND flash).  The vendor parser maps a
# strip's flash address to a partition name through /proc/mtd; offsets/sizes follow the three
# extents of the vendor image (0:APPSBL @0x2a0000, rootfs @0x800000, 0:WIFIFW @0x3c00000) and the
# partition names that the vendor's own /etc/init.d/firmware uses.
cat > "$lab/mtd" <<'MTD'
dev:    size   erasesize  name
mtd0: 002a0000 00020000 "lab:preboot"
mtd1: 00100000 00020000 "0:APPSBL"
mtd2: 00460000 00020000 "lab:bootconfig"
mtd3: 03400000 00020000 "rootfs"
mtd4: 00400000 00020000 "0:WIFIFW"
MTD
install -m 0755 "$EV/guest-init"  "$lab/init"
install -m 0755 "$EV/guest-watch" "$lab/watch"
install -m 0755 "$EV/board-late"  "$lab/board-late"
# U-Boot environment stand-in holding only the MAC of the first virtual NIC (read by fw_printenv)
python3 -I - <<'ENV'
import struct, zlib
from pathlib import Path
payload = b'ethaddr=52:54:00:09:19:01\x00\x00'.ljust(0x40000 - 4, b'\0')
Path('system/lab/env.bin').write_bytes(struct.pack('<I', zlib.crc32(payload)) + payload)
ENV
# PoC additions (this run): board-wired + operator channel
install -m 0755 "$EV/board-wired" "$lab/board-wired"
install -m 0755 "$here/pocwatch"  "$lab/pocwatch"
printf '%s\n' '#!/bin/sh' 'set -- /dev/vport*p1' 'dst=$1' '[ -c "$dst" ] || dst=/dev/console' \
  '/bin/sh /lab/board-wired' '/bin/sh /lab/pocwatch </dev/null >"$dst" 2>&1 &' > "$lab/prepare"
chmod 0755 "$lab/prepare"
mkdir -p "$lab/poc"
cp "$FORGED" "$lab/poc/forged.bin"
cp "$BADSUM" "$lab/poc/badsum.bin"

# 3) newc cpio + /dev/console (5,1) + trailer
(cd system && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet) > guest.cpio
python3 -I - <<'PY'
from pathlib import Path
p = Path('guest.cpio')
with p.open('ab') as f:
    for ino, name, mode, major, minor in [(1, 'dev/console', 0o20600, 5, 1), (2, 'TRAILER!!!', 0, 0, 0)]:
        f.write(b'070701' + b''.join(f'{i:08x}'.encode() for i in (ino, mode, 0, 0, 1, 0, 0, 0, 0, major, minor, len(name) + 1, 0)) + name.encode() + b'\0')
        f.write(b'\0' * (-f.tell() % 4))
    f.write(b'\0' * (-f.tell() % 512))
PY
ls -l guest.cpio
sha256sum "$FORGED" "$BADSUM"
echo "lab files:"; ls -l "$lab"
