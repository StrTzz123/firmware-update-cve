#!/bin/bash
# B10-26: hardware-provided identity nodes that the vendor upgrader reads (sysfs/procfs), as plain files
# for the qemu-user jail.  Nothing here patches a vendor binary.
# usage: mkfake.sh <fake_dir> [boot_version]      (default 1.0.1.00000001 = older than the package [boot2] ver)
set -euo pipefail
F=$1; BV=${2:-1.0.1.00000001}
mkdir -p "$F/sys/rgos" "$F/proc/setmac" "$F/etc" "$F/tmp"
printf '%s\n' "$BV" > "$F/sys/rgos/boot_version"
printf 'nbs5700-nag\n' > "$F/sys/rgos/board_name"
printf '0x20140290\n' > "$F/proc/setmac/ProductID"              # first entry of the package sup_list
printf '1234567890123\n' > "$F/proc/setmac/serial0"
printf '1234567890\n' > "$F/proc/setmac/projectid"
# the running kernel is identified from the kernel command line (upgrade_get_dev_kernel_ver)
printf 'console=ttyS0,115200 root=/dev/mtdblock5 rootfstype=jffs2 ker_name=vmlinux-3.10.18.00000001\n' > "$F/proc/cmdline"
printf 'rootfs_version: 1.0.0.00000001\n' > "$F/etc/rootfs_ver"  # device simulates an older build
: > "$F/tmp/.debug_upgrade_log"                                   # its presence enables the vendor debug log
echo "fake device nodes in $F (boot_version=$BV)"
