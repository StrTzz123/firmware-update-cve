set -euo pipefail
p=_work/overlay
mkdir -p "$p/lab" "$p/etc_Model/etc_EMMC_EVB/init.d"
cp _work/modules/lib/modules/*/kernel/{net/core/failover,drivers/net/{net_failover,virtio_net},drivers/block/virtio_blk}.ko "$p/lab/"
cp _work/modfs/modules/*/kernel/{crypto/crc32c_generic,lib/crc16,fs/{mbcache,jbd2/jbd2,ext4/ext4}}.ko "$p/lab/"
install -m 755 out/S02virt "$p/etc_Model/etc_EMMC_EVB/init.d/S02virt"
install -m 755 out/observe "$p/lab/observe"
for i in a b c; do
  d="_work/nand-$i.raw"
  if [ ! -e "$d" ]; then
    truncate -s 128M "$d"
    mkfs.ext4 -q -F -L "lab-$i" -O '^orphan_file,^metadata_csum_seed,^64bit,^metadata_csum' "$d"
  fi
done
(
  cd "$p"
  chmod 755 . lab etc_Model etc_Model/etc_EMMC_EVB etc_Model/etc_EMMC_EVB/init.d
  find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0 >../overlay.cpio
)
cat _work/vendor.cpio _work/overlay.cpio >_work/guest.cpio
