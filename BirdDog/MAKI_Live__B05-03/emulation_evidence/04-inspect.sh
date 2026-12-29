set -eu
. "$HOME/lab_runs/B05-03/out/env.sh"
qemu-system-arm --version >out/qemu-version.txt
qemu-system-arm -M help >out/arm-machines.txt
K=$HOME/datasets/kernels/arm_virt
sha256sum _work/{Image,m6.dtb,ram.cpio,app.ubi} "$K"/vmlinuz-6.1.0-50-armmp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko _work/rootfs/app/web/www/htdocs/index.html >out/images.sha256
{
  for i in _work/rootfs/backup/*.ubifs; do file "$i"; ubireader_display_info "$i"; done
  ubireader_extract_files -o _work/param _work/rootfs/backup/parameter.ubifs
  find _work/param -printf '%y %p %s\n'
} >out/parameter-layout.txt 2>&1
{
  cd _work/rootfs
  cat etc/inittab etc/init.d/rcS
  grep -nE '^(/app/service/|/app/bin/|telnetd |ubiattach |mount |ln -snf |ifconfig |.*mma_heap=|.*MACAddress)' app/shell/start.sh
  ls -l usr/sbin/httpd init
} >out/startup.txt
