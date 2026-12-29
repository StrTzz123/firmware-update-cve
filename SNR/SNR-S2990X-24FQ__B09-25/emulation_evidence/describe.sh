#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab_runs/B09-25"
{
    date -Is
    uname -srm
    qemu-system-arm --version
    qemu-system-arm -machine help
    echo "Pre-existing ARM kernel"
    file "$HOME"/datasets/kernels/arm_virt/vmlinuz-*
    grep -E 'CONFIG_(ARCH_VIRT|CPU_BIG_ENDIAN|CPU_ENDIAN_BE8|SERIAL_AMBA_PL011|VIRTIO_MMIO)' "$HOME"/datasets/kernels/arm_virt/config-*
    echo "Built ARM kernel"
    file "${B09_KERNEL_DIR:-out}/virt-be.zImage"
    sha256sum "${B09_KERNEL_DIR:-out}/virt-be.zImage"
    grep -E 'CONFIG_(ARCH_VIRT|CPU_BIG_ENDIAN|CPU_ENDIAN_BE8|SERIAL_AMBA_PL011|VIRTIO_MMIO|COMPAT_32BIT_TIME|MTD_MTDRAM|MTD_CMDLINE_PARTS|JFFS2_FS=)' "${B09_KERNEL_DIR:-out}/virt-be.config"
    curl -q --version
} > "${B09_LOGDIR:-out}/environment.txt"
{
   for rev in R1 R2; do
      echo "## $rev"
      root=_work/$rev/rootfs
      for s in inittab init.sh fstab profile; do
          echo "----- $rev /etc/$s -----"
          sha256sum "$root/etc/$s"
          cat "$root/etc/$s"
      done
      echo "----- $rev dynamic dependencies -----"
      for f in _work/"$rev"/nos "$root/nos_console"; do
          echo "$f"
          readelf -l "$f" | grep interpreter
          readelf -d "$f" | grep NEEDED
      done
      for f in "$root"/lib/modules/*; do
          module=$f
          if [[ "$f" == *.lzma ]]; then
              module="_work/$rev/$(basename "$f" .lzma)"
              lzma -dc "$f" > "$module"
          fi
          file "$module"
          readelf -p .modinfo "$module" | grep -E 'vermagic|depends='
      done
   done
} > "${B09_LOGDIR:-out}/init-info.txt"
