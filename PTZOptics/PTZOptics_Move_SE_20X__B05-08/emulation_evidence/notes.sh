set -eu
{
  date -Ins
  uname -srm
  qemu-system-arm --version
  qemu-system-arm -machine help | grep -Ei '^virt |mstar|sigmastar' || :
  python --version
  debugfs -V 2>&1
  curl --version | head -1
  printf '\n# Firmware version and file checksums\n'
  cat _work/customer/version_file _work/customer/device_model_file
  sha256sum _work/rootfs/{bin/busybox,etc/inittab,etc/init.d/rcS} _work/customer/{vhd_app,vhd_start.sh,upgrade,lighttpd/sbin/lighttpd,www/cgi-bin/fastcgi.fcgi,www/index.html,www/protected.html,www/css/bootstrap.css}
  printf '\n# Firmware recovery to eMMC mapping (read only)\n'
  grep -nE 'mount -t ext4|simg2img|dd if=' _work/rootfs-recovery/home/restore_upgrade_emmc.sh
  printf '\n# inittab and rcS\n'
  cat _work/rootfs/etc/inittab
  grep -nE 'mount -t ext4|init.d/S|vhd_start.sh' _work/rootfs/etc/init.d/rcS
  printf '\n# Network defaults\n'
  grep -E '^(netdev|dhcp|ipaddr|netmask|gateway)=' _work/customer/loadNetwork
  printf '\n# Vendor startup\n'
  grep -nE '^([.]/|cd /customer/lighttpd|export LD_LIBRARY_PATH|[[:space:]]+[.]/nvt|insmod /customer/vhd)' _work/customer/vhd_start.sh
  printf '\n# Web configuration\n'
  grep -nE '^([[:space:]]*(var.server_root|index-file.names|server.document-root|include |server.upload-dirs)|.*"protected.html")' _work/customer/lighttpd/config/lighttpd.conf
  grep -nE 'fastcgi.server|/api|socket|bin-path' _work/customer/lighttpd/config/conf.d/fastcgi.conf
  printf '\n# Initramfs configuration and module support\n'
  grep -E '^CONFIG_(SMP|NR_CPUS|VIRTIO|VIRTIO_NET|VIRTIO_MMIO|EXT4_FS|BLK_DEV_INITRD)=' ~/datasets/kernels/arm_virt/config-6.1.0-50-armmp
} > "$O/context.txt"
