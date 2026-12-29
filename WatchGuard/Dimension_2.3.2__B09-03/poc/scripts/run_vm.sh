#!/bin/sh
# Boot the emulated WatchGuard Dimension appliance in full-system QEMU (x86-64, KVM if available).
# The whole guest root filesystem is an initramfs; PID 1 (/init) runs the PoC and powers off.
# Everything the PoC prints on the serial console is written to stdout.
# usage: run_vm.sh <work_dir> [timeout_sec]
W=$1; T=${2:-300}
python3 -I "$W/scripts/mkinitramfs.py" "$W/vm/rootfs" "$W/vm/rootfs.cpio.gz" || exit 1
timeout "$T" qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m 4096 \
  -kernel "$W/dl_kernel/kx/boot/vmlinuz-5.4.0-216-generic" \
  -initrd "$W/vm/rootfs.cpio.gz" \
  -append "console=ttyS0 rdinit=/init panic=-1 loglevel=3" \
  -device isa-debug-exit,iobase=0xf4,iosize=0x04 \
  -nographic -no-reboot -monitor none -nic none
rc=$?
echo "qemu exit code: $rc (1 = guest reached the end of the PoC and hit isa-debug-exit)"
