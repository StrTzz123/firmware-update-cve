set -euo pipefail
. "$HOME/lab_runs/B05-03/out/env.sh"
mkdir -p _work/extra/qemu
cp "$HOME"/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko _work/extra/qemu/
cp out/preinit _work/extra/preinit
if [ "${1:-}" = plus ]; then cp out/observe-plus _work/extra/qemu/observe; else cp out/observe _work/extra/qemu/observe; fi
chmod 755 _work/extra/preinit _work/extra/qemu/observe
pack_tree() {
  (cd "$1"; LC_ALL=C find . -print0 | LC_ALL=C sort -z | cpio --quiet --null -o -H newc -R 0:0)
}
if [ ! -s _work/base.cpio ]; then pack_tree _work/rootfs >_work/base.cpio; fi
{ cat _work/base.cpio; pack_tree _work/extra; } | gzip -1 >_work/virt.cpio.gz
ls -l _work/base.cpio _work/virt.cpio.gz
