set -euo pipefail
(
  cd _work/rootfs
  find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0 >../vendor.cpio
)
status=0
timeout -k 3s 18s qemu-system-aarch64 -name B03-25-vendor -machine virt,gic-version=2 -accel tcg -cpu cortex-a53 -smp 2 -m 1024 -nodefaults -no-reboot -display none -monitor none -serial file:out/vendor.console.log -nic none -kernel _work/Image.vendor -initrd _work/vendor.cpio -pidfile _work/vendor.pid -append 'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=8 panic=-1' >out/vendor.qemu.log 2>&1 || status=$?
printf '%s\n' "$status" >out/vendor.exit
wc -c out/vendor.console.log
cat out/vendor.qemu.log
