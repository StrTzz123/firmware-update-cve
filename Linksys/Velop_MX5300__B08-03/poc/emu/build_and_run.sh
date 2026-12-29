#!/usr/bin/env bash
# B08-03 (Linksys Velop MX5300 1.1.10.208526): build the lab initramfs and boot the vendor userland.
#
#   build_and_run.sh [run-output-dir]
#
# Scratch goes to <report_dir>/_work (delete it afterwards). Nothing is written outside report_dir.
# Needs: qemu-system-arm, cpio, cksum, curl, ubireader (conda env iotverify), kernel + modules in
#        ~/datasets/kernels/arm_virt (vmlinuz-6.1.0-50-armmp, modules/virtio_*.ko ...).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
REPORT=$(cd "$HERE/../.." && pwd)
FW=${FW:-/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_08/linksys/FW_MX5300_1.1.10.208526_prod.img}
W="$REPORT/_work"
OUT=${1:-"$W/run-$(date +%Y%m%d-%H%M%S)"}
KDIR=${KDIR:-$HOME/datasets/kernels/arm_virt}
export PATH="$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH"
ROOT="$W/fs/1702123468/ubifs"
mkdir -p "$W/poc"

# 1) vendor rootfs: FIT (0x0..0x600000) | UBI (volume "ubifs") | 256-byte ".LINKSYS." trailer
if [ ! -s "$W/root.cpio.gz" ]; then
    dd if="$FW" of="$W/root.ubi" bs=1M skip=6 status=none
    python3 -I "$HERE/extract_modes.py" "$W/root.ubi" "$W/fs"
    test -x "$ROOT/bin/busybox"
    (cd "$ROOT" && find . -print0 | LC_ALL=C sort -z \
        | cpio --null -o -H newc --owner=0:0 --reproducible 2>/dev/null | gzip -1n > "$W/root.cpio.gz")
fi

# 2) forged image: /etc/version changed, UBIFS node CRC and trailer checksum recomputed
if [ ! -s "$W/poc/restamped.img" ]; then
    python3 -I "$REPORT/poc/forge_linksys_img.py" "$FW" "$W/poc/restamped.img"
fi

# 3) lab fragment appended after the vendor rootfs (/lab/...), then boot
S="$W/stage"
mkdir -p "$S/lab/poc" "$S/lab/www"
cp "$KDIR"/modules/virtio_mmio.ko "$KDIR"/modules/virtio-rng.ko "$KDIR"/modules/failover.ko \
   "$KDIR"/modules/net_failover.ko "$KDIR"/modules/virtio_net.ko "$KDIR"/modules/virtio_console.ko "$S/lab/"
cp "$HERE/entry.sh" "$HERE/observe.sh" "$HERE/poc.sh" "$S/lab/"
cp "$HERE/www/serve.sh" "$HERE/www/fw_update.json" "$S/lab/www/"
chmod 755 "$S/lab/entry.sh" "$S/lab/observe.sh" "$S/lab/poc.sh" "$S/lab/www/serve.sh"
[ -z "${POC_SKIP_GATE:-}" ] || : > "$S/lab/skip-gate"      # run only section [5] (fwupd)
[ -e "$S/lab/poc/restamped.img" ] || ln "$W/poc/restamped.img" "$S/lab/poc/restamped.img"
(cd "$S" && find . -print0 | LC_ALL=C sort -z \
    | cpio --null -o -H newc --owner=0:0 --reproducible 2>/dev/null | gzip -1n > "$W/lab.cpio.gz")
cat "$W/root.cpio.gz" "$W/lab.cpio.gz" > "$W/boot-poc.cpio.gz"
ls -l "$W/boot-poc.cpio.gz"
python3 -I "$HERE/launch.py" --work "$W" --out "$OUT"
