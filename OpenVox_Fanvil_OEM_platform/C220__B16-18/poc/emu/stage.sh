#!/usr/bin/env bash
# Build a RAM-only boot image for the B16-18 full-system run (QEMU ARM virt + Debian armmp kernel).
# The vendor filesystems are used as shipped: kernel-embedded initramfs at /, SquashFS "customer"
# at /customer and SquashFS "app" at /app (the two MTD mounts of etc/init.d/sigmastar_init.sh are
# replaced because the VM has no NAND).  Vendor programs are not modified.
# usage: stage.sh <firmware.z> <work dir>     -> <work dir>/rootfs and <work dir>/extended.cpio.gz
set -euo pipefail
export PATH="$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH"
FW="$(readlink -f "$1")"; W="$(mkdir -p "$2"; cd "$2" && pwd)"
HERE="$(cd "$(dirname "$0")" && pwd)"
ARM="$HOME/datasets/kernels/arm_virt"
ROOT="$W/rootfs"
mkdir -p "$W/overlay/etc/init.d" "$W/overlay/lab" "$W/props/usr/script" "$W/props/lab" "$ROOT/lab"
rm -rf "$ROOT/customer" "$ROOT/app"
# 1. container: uImage @384 (XZ) -> Linux 4.9.84 -> gzip newc initramfs @3360900 ; SquashFS @5279132 (/customer) and @7797284 (/app)
python3 -I - "$FW" "$W" <<'PY'
import lzma, pathlib, struct, sys, zlib
fw, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
d = fw.read_bytes()
assert d[0:16] == b'+<_>)<(>*<&>^<%>' and d[0x180:0x184] == b'\x27\x05\x19\x56'
e = lambda i: struct.unpack('>III', d[0x6c + 12 * i:0x6c + 12 * i + 12])
k = lzma.decompress(d[0x1c0:0x180 + e(0)[1]])          # entry 0 = uImage: 64-byte header + XZ payload
c = zlib.decompressobj(31); cpio = c.decompress(k[3360900:])
assert cpio.startswith(b'070701') and c.eof
(out / 'base.cpio').write_bytes(cpio)
(out / 'parts.txt').write_text('%s %d %d\n' % ('customer', 0x180 + e(0)[1], e(1)[1]) + '%s %d %d\n' % ('app', 0x180 + e(0)[1] + e(1)[1] + e(2)[1], e(3)[1]))
print('kernel %d bytes, initramfs %d bytes' % (len(k), len(cpio)))
PY
read -r n1 o1 s1 < <(grep '^customer ' "$W/parts.txt"); read -r n2 o2 s2 < <(grep '^app ' "$W/parts.txt")
( cd "$ROOT" && cpio -idm --no-absolute-filenames --no-preserve-owner --nonmatching dev/console < "$W/base.cpio" ) > "$W/extract-base.log" 2>&1
unsquashfs -processors 2 -no-progress -offset "$o1" -d "$W/$n1" "$FW" > "$W/extract-$n1.log" 2>&1
unsquashfs -processors 2 -no-progress -offset "$o2" -d "$W/$n2" "$FW" > "$W/extract-$n2.log" 2>&1
mv -T "$W/$n1" "$ROOT/$n1"; mv -T "$W/$n2" "$ROOT/$n2"
# 2. the vendor initramfs verbatim (keeps its /dev/console node) + app/customer + virtio modules + lab init
for m in virtio_mmio failover net_failover virtio_net virtio-rng; do cp "$ARM/modules/$m.ko" "$ROOT/lab/"; done
install -m 0755 "$HERE/lab-init.sh" "$ROOT/lab-init"
touch "$W/overlay/lab/normal"
init=etc/init.d/sigmastar_init.sh
sed -e 's@^mount -t jffs2 mtd:userdata /userdata@echo "LAB: initialize RAM /userdata from /customer/userdata"\ncp -a /customer/userdata/. /userdata/@' \
    -e 's@mount -t squashfs /dev/mtdblock6 /customer@echo "LAB: /customer already packed into initramfs"@' \
    -e 's@mount -t squashfs /dev/mtdblock[57] /app@echo "LAB: /app already packed into initramfs"@' \
    "$ROOT/$init" > "$W/overlay/$init"
chmod 755 "$W/overlay/$init"
# 3. productprop.txt: the 13 lines shared by all 10 hardware profiles (screen size, LCD SPI pins) so that XGUI stays up
python3 -I - "$ROOT" "$W/props/usr/script/productprop.txt" <<'PY'
import pathlib, sys
src = pathlib.Path(sys.argv[1]) / 'usr/script'
files = sorted(src.glob('[0-9]*_productprop.txt'))
sets = [f.read_bytes().splitlines() for f in files]
same = [r for r in sets[0] if b'=' in r and not r.startswith(b'#') and all(r in o for o in sets)]
assert b'sys.screen.resolution.ratio=132*64' in same
pathlib.Path(sys.argv[2]).write_bytes(b'\r\n'.join(same) + b'\r\n')
print('shared productprop lines:', len(same))
PY
( cd "$ROOT"; find app customer lab lab-init -print0 | LC_ALL=C sort -z | cpio --null --quiet --owner=0:0 -o -H newc ) > "$W/extra.cpio"
( cd "$W/overlay"; printf '%s\n' "$init" lab/normal | cpio --quiet --owner=0:0 -o -H newc ) > "$W/overlay.cpio"
( cd "$W/props"; printf '%s\n' usr/script/productprop.txt | cpio --quiet --owner=0:0 -o -H newc ) > "$W/props.cpio"
cat "$W/base.cpio" "$W/extra.cpio" "$W/overlay.cpio" "$W/props.cpio" | gzip -1 > "$W/extended.cpio.gz"
ls -l "$W/extended.cpio.gz"
