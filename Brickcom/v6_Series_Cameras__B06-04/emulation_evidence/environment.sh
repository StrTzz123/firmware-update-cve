#!/usr/bin/env bash
set -eu
{
  date -Is
  hostname
  uname -srmo
  qemu-system-arm --version
  python --version
  curl --version | head -1
  cpio --version | head -1
  unsquashfs -version | head -2
  sha256sum ~/lab_runs/B06-04/emu_boot_probe.py ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp ~/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio_console}.ko
  grep -E 'CONFIG_(AEABI=|KUSER_HELPERS=|MTD=|MTD_RAM=|MTD_BLOCK=|JFFS2_FS=|UEVENT_HELPER=|UEVENT_HELPER is|ARM_VIRT=|VIRTIO_NET=|VIRTIO_MMIO=|VIRTIO_CONSOLE=)' ~/datasets/kernels/arm_virt/config-6.1.0-50-armmp
  echo '--- helper detection paths ---'
  grep -nE 'mini_httpd|/sbin/httpd' ~/IotAgentQemu/experiments/mvp_guardrailed_harness/resource_closure.py
  echo '--- startup entry points ---'
  cd "$RUN/_work/squashfs"
  cat squashfs_init etc/inittab etc/init.d/rc.sysinit
} > "$RUN/out/environment.txt" 2>&1
