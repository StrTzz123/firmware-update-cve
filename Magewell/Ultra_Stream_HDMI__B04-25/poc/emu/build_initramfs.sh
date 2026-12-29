#!/bin/bash
# Build the lab initramfs for B04-25 (Magewell Ultra Stream HDMI, Rev E user space):
#   vendor ramdisk.cpio (unmodified) + /dev/console node + a small overlay:
#     etc/rcS.d/S01lab        virtio network (generic 6.1 armmp kernel, slirp 10.0.2.15)
#     etc/init.d/sbox.sh      vendor start script with LOG_FILE=/dev/console so the
#                             printf() trace of sbox (US_UPGRADE_MODULE) reaches the serial log
#     etc/hosts               points the hard-coded update hosts at the fake server (slirp host 10.0.2.2)
#     etc/rc5.d/S99zzagent    guest agent: fetches shell commands from the fake server and runs them
#     lab/*.ko                virtio modules for the generic kernel
# Nothing in the vendor binaries or web files is changed.
# Usage: build_initramfs.sh <rev_dir> <work_dir> [<kernel_modules_dir>]
set -euo pipefail
E=$1; W=$2; MOD=${3:-$HOME/datasets/kernels/arm_virt/modules}
HERE=$(cd "$(dirname "$0")" && pwd)
[[ -s "$E/ramdisk.cpio" && -s "$E/rootfs/etc/init.d/sbox.sh" ]] || { echo "usage: $0 <rev_dir> <work_dir> [modules_dir]" >&2; exit 2; }
ADD=$W/add
rm -rf "$ADD"; mkdir -p "$ADD/etc/rcS.d" "$ADD/etc/rc5.d" "$ADD/etc/init.d" "$ADD/lab"
for m in virtio_mmio failover net_failover virtio_net virtio-rng; do cp "$MOD/$m.ko" "$ADD/lab/"; done
install -m 755 "$HERE/guest/S01lab" "$ADD/etc/rcS.d/S01lab"
install -m 755 "$HERE/guest/S99zzagent" "$ADD/etc/rc5.d/S99zzagent"
# Only the log destination of the vendor init script is changed (stdout of sbox -> serial console).
sed 's#^LOG_FILE=.*#LOG_FILE="/dev/console"#' "$E/rootfs/etc/init.d/sbox.sh" > "$ADD/etc/init.d/sbox.sh"
chmod 755 "$ADD/etc/init.d/sbox.sh"
printf '%s\n' '# B04-25 lab: hard-coded update hosts -> fake server (QEMU slirp host address)' \
  '10.0.2.2 upgrade.magewell.net upgrade.magewell.com test1.magewell.cc' > "$ADD/etc/hosts"
python3 -I "$HERE/mkconsole.py" "$W/console.cpio"
( cd "$ADD" && find lab etc -print0 | cpio --null -o -H newc --owner=0:0 --quiet ) > "$W/extra.cpio"
cat "$E/ramdisk.cpio" "$W/console.cpio" "$W/extra.cpio" > "$W/run.cpio"
echo "run.cpio: $(stat -c %s "$W/run.cpio") bytes"
echo "--- overlay entries"; cpio -itv --quiet < "$W/extra.cpio"
