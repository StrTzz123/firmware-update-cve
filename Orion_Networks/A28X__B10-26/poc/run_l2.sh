#!/bin/bash
# B10-26 Level-2 run: vendor CLI `/sbin/upgrade -f <pkg>` under qemu-mips inside a bwrap jail.
#   jail root = the vendor rootfs (read-only); the only host binary is the static qemu-mips at /mnt/qemu;
#   own user/pid/net/ipc/uts namespaces; /tmp, /data, /boot are private tmpfs; packages read-only at /mnt/pkg;
#   hardware-provided sysfs/procfs nodes are plain files from <fake>/ (see mkfake.sh). No vendor binary is patched:
#   the MIPS code that parses and validates the package is the original libupgrade.so.1.1 of the firmware.
# usage: run_l2.sh <rootfs> <pkg_dir> <pkg_file> <logfile> <fake_dir> [timeout_s]
R=$1; P=$2; PKG=$3; LOG=$4; FAKE=$5; T=${6:-300}
: > "$FAKE/tmp/.debug_upgrade_log"        # the vendor appends to it: start every case with an empty log
JAIL=(bwrap --unshare-user --unshare-net --unshare-ipc --unshare-uts --unshare-pid --die-with-parent --new-session
      --ro-bind "$R" / --dev /dev --tmpfs /tmp --bind "$FAKE/tmp/.debug_upgrade_log" /tmp/.debug_upgrade_log
      --tmpfs /data --tmpfs /boot --tmpfs /mnt
      --ro-bind /usr/bin/qemu-mips /mnt/qemu --ro-bind "$P" /mnt/pkg
      --tmpfs /sys --ro-bind "$FAKE/sys/rgos" /sys/rgos
      --tmpfs /proc --ro-bind "$FAKE/proc/setmac" /proc/setmac --ro-bind "$FAKE/proc/cmdline" /proc/cmdline
      --ro-bind "$FAKE/etc/rootfs_ver" /etc/rootfs_ver
      --clearenv --setenv PATH /no-such-dir --setenv HOME /root --chdir /)
{
  echo "\$ bwrap --unshare-user --unshare-net --unshare-ipc --unshare-uts --unshare-pid --die-with-parent --new-session \\"
  echo "    --ro-bind <vendor rootfs> / --dev /dev --tmpfs /tmp --bind <fake>/tmp/.debug_upgrade_log /tmp/.debug_upgrade_log \\"
  echo "    --tmpfs /data --tmpfs /boot --tmpfs /mnt --ro-bind qemu-mips /mnt/qemu --ro-bind <pkgs> /mnt/pkg \\"
  echo "    --tmpfs /sys --ro-bind <fake>/sys/rgos /sys/rgos --tmpfs /proc --ro-bind <fake>/proc/setmac /proc/setmac \\"
  echo "    --ro-bind <fake>/proc/cmdline /proc/cmdline --ro-bind <fake>/etc/rootfs_ver /etc/rootfs_ver \\"
  echo "    --clearenv --setenv PATH /no-such-dir --setenv HOME /root --chdir / --"
  echo "    /mnt/qemu -L / /sbin/upgrade -f /mnt/pkg/$PKG"
  timeout -s KILL "$T" script -qec "${JAIL[*]} -- /mnt/qemu -L / /sbin/upgrade -f /mnt/pkg/$PKG" /dev/null 2>&1
  echo "[exit status: $?]   (124/137 = lab timeout after ${T}s)"
} < /dev/null | tr -d '\r' | sed "s#$P/##g; s#$R#<rootfs>#g; s#$FAKE#<fake>#g" > "$LOG"
tail -n 60 "$LOG"
