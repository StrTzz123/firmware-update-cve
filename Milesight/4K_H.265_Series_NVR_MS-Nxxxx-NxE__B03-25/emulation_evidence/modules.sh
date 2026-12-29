set -euo pipefail
mkdir -p _work/modules
( cd _work/modules
  gzip -dc ../initramfs-virt | cpio -idmu --no-absolute-filenames 'lib/modules/*/modules.dep' 'lib/modules/*/modules.builtin' 'lib/modules/*/failover.ko' 'lib/modules/*/net_failover.ko' 'lib/modules/*/virtio_net.ko' 'lib/modules/*/virtio_blk.ko' 'lib/modules/*/virtio_mmio.ko'
  grep -E '/(failover|net_failover|virtio_net|virtio_blk|virtio_mmio|virtio_pci|ext4)\.ko' lib/modules/*/modules.{dep,builtin}
)
