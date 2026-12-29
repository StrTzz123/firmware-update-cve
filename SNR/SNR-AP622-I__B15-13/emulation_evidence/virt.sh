# Source in a bash shell at the task root. No writable block devices or host shares.
QEMU=(qemu-system-aarch64 -name B15-13 -accel tcg -cpu cortex-a53 -smp 2 -m 512M -nodefaults -no-user-config -display none -monitor none -no-reboot)
MACHINE=virt,gic-version=2
NETDEV=(-device virtio-net-device,netdev=n0,mac=52:54:00:15:13:01)
