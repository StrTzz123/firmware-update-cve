qemu-system-arm -name B08-19-lab-r4-final -machine virt,highmem=off -cpu cortex-a15 -accel tcg,thread=multi -smp 2 -m 512M \
  -nodefaults -display none -monitor none -no-reboot \
  -kernel /home/tangzhizhuo/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp -initrd /home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Dinstar/C60U_C60UP_C60U-W_C60UP-W_C60U-T_C60UP-T__B08-19/_work/vm/rootfs.cpio \
  -append 'console=ttyAMA0,115200 rdinit=/lab/start net.ifnames=0 loglevel=4 panic=-1' \
  -netdev user,id=lab,restrict=on,ipv6=off,net=192.168.76.0/24,host=192.168.76.2,dhcpstart=192.168.76.10 \
  -device virtio-net-device,netdev=lab,mac=52:54:00:08:19:01 \
  -drive file=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Dinstar/C60U_C60UP_C60U-W_C60UP-W_C60U-T_C60UP-T__B08-19/_work/vm/roms.img,format=raw,if=none,id=romd -device virtio-blk-device,drive=romd \
  -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-device,rng=rng0 \
  -serial file:/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Dinstar/C60U_C60UP_C60U-W_C60UP-W_C60U-T_C60UP-T__B08-19/_work/vm/runs/r4-final/console.log -pidfile /home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Dinstar/C60U_C60UP_C60U-W_C60UP-W_C60U-T_C60UP-T__B08-19/_work/vm/runs/r4-final/qemu.pid
