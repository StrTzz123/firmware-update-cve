#!/usr/bin/env bash
# vm_launch.sh — boot the UNMODIFIED SolidRun .wic image in full-system QEMU (qemu-system-aarch64 -M virt).
#
# The vendor kernel (rootfs /boot/Image) is passed with -kernel, the .wic image itself (MBR: p1 FAT boot,
# p2 ext4 rootfs) is attached as a virtio disk through a throw-away qcow2 overlay, so the vendor rootfs,
# systemd unit files, /etc/shadow, dropbear and telnetd run exactly as shipped.
# Networking is QEMU user-mode with restrict=on (guest cannot reach anything beyond the host loopback);
# guest 22 (dropbear) and 23 (telnetd) are forwarded to 127.0.0.1 only.
#
# usage: vm_launch.sh <run_dir> <vendor_Image> <image.wic> <host_ssh_port> <host_telnet_port> [tcg]
set -euo pipefail
RUN="$1"; IMG="$2"; WIC="$3"; HSSH="$4"; HTEL="$5"; MODE="${6:-}"
mkdir -p "$RUN"
# The server's qemu-system-aarch64 (Debian 10.2.1) is built without KVM support for aarch64 guests
# ("-accel kvm: invalid accelerator kvm"), so full-system aarch64 always runs under TCG here.
if qemu-system-aarch64 -accel help 2>/dev/null | grep -q '^kvm'; then
  ACCEL=(-accel kvm -cpu host -smp 4)                          # hardware virtualisation (if available)
else
  ACCEL=(-accel tcg,thread=multi -cpu cortex-a53 -smp 4)      # software emulation (slow)
fi
qemu-img create -f qcow2 -F raw -b "$WIC" "$RUN/overlay.qcow2" >/dev/null
qemu-system-aarch64 -M virt -m 2048 "${ACCEL[@]}" \
  -kernel "$IMG" \
  -append "console=ttyAMA0,115200 root=/dev/vda2 rootwait rw" \
  -drive "file=$RUN/overlay.qcow2,if=none,format=qcow2,id=hd0" \
  -device virtio-blk-device,drive=hd0 \
  -netdev "user,id=n0,restrict=on,hostfwd=tcp:127.0.0.1:${HSSH}-:22,hostfwd=tcp:127.0.0.1:${HTEL}-:23" \
  -device virtio-net-device,netdev=n0 \
  -display none -monitor "unix:$RUN/monitor.sock,server,nowait" \
  -serial "file:$RUN/serial.log" -pidfile "$RUN/qemu.pid" -daemonize
# echo the real command line from /proc (for the report)
sleep 1
PID="$(cat "$RUN/qemu.pid")"
tr '\0' ' ' < "/proc/$PID/cmdline"; echo
echo "qemu pid: $PID  run_dir: $RUN  ssh: 127.0.0.1:$HSSH  telnet: 127.0.0.1:$HTEL"
