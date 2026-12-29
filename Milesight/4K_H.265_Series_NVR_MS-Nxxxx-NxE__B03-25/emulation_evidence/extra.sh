set -eu
p=_work/overlay/etc_Model/etc_EMMC_EVB/init.d
truncate -s 16M _work/nand-d.raw
sed '/^ls -l \/dev\/vd/i ln -s /dev/vdd /dev/mmcblk1p2' out/S02virt >"$p/S02virt"
install -m 755 out/S98web "$p/S98web"
(
  cd _work/overlay
  find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0 >../overlay.cpio
)
cat _work/vendor.cpio _work/overlay.cpio >_work/guest.cpio
