#!/bin/bash
# B08-19 lab: build an initramfs from the extracted firmware rootfs (+ lab files + ROM images)
# and boot it on qemu-system-arm (virt, cortex-a15) with the Debian armmp kernel, the way the
# Codex "compat" boot did.  usage: run.sh <run-name> <rom-file> [<rom-file> ...]
# Everything is written below _work/vm/runs/<run-name>/ (logs) and _work/vm/ (scratch cpio).
set -euo pipefail
export PATH="$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH"
W="$(cd "$(dirname "$0")/.." && pwd)"
name="$1"; shift
k="$HOME/datasets/kernels/arm_virt"
out="$W/vm/runs/$name"
if pgrep -f 'B08-19-lab' >/dev/null 2>&1; then echo 'a B08-19 lab VM is already running' >&2; exit 3; fi
mkdir -p "$out" "$W/vm/add/lab" "$W/vm/add/roms"
rm -f "$W/vm/add/lab"/* "$W/vm/add/roms"/*
cp "$k"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng,virtio_console,virtio_blk}.ko "$W/vm/add/lab/"
install -m 755 "$W/vm/guest-start.sh" "$W/vm/add/lab/start"
install -m 755 "$W/vm/guest-test.sh" "$W/vm/add/lab/test"
: >"$W/vm/add/roms/list"
rm -rf "$W/vm/roms"; mkdir -p "$W/vm/roms"
for r in "$@"; do
    b="$(basename "$r")"; cp "$r" "$W/vm/roms/$b"; echo "$b" >>"$W/vm/roms/list"
done
( cd "$W/vm/roms" && find . -mindepth 1 -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >"$W/vm/roms.img" 2>>"$out/build.log"
truncate -s %512 "$W/vm/roms.img"
( cd "$W/rootfs" && find . -mindepth 1 -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >"$W/vm/rootfs.cpio" 2>"$out/build.log"
( cd "$W/vm/add" && find . -mindepth 1 -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >>"$W/vm/rootfs.cpio" 2>>"$out/build.log"
{
  date -Is; qemu-system-arm --version | head -1
  sha256sum "$k/vmlinuz-6.1.0-50-armmp" "$W/vm/add/lab/"* "$W/vm/add/roms/"*
} >"$out/build.info"
cat >"$out/qemu.cmd" <<EOF
qemu-system-arm -name B08-19-lab-$name -machine virt,highmem=off -cpu cortex-a15 -accel tcg,thread=multi -smp 2 -m 512M \\
  -nodefaults -display none -monitor none -no-reboot \\
  -kernel $k/vmlinuz-6.1.0-50-armmp -initrd $W/vm/rootfs.cpio \\
  -append 'console=ttyAMA0,115200 rdinit=/lab/start net.ifnames=0 loglevel=4 panic=-1' \\
  -netdev user,id=lab,restrict=on,ipv6=off,net=192.168.76.0/24,host=192.168.76.2,dhcpstart=192.168.76.10 \\
  -device virtio-net-device,netdev=lab,mac=52:54:00:08:19:01 \\
  -drive file=$W/vm/roms.img,format=raw,if=none,id=romd -device virtio-blk-device,drive=romd \\
  -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-device,rng=rng0 \\
  -serial file:$out/console.log -pidfile $out/qemu.pid
EOF
date -Is >"$out/start"
timeout -k 10 300 qemu-system-arm -name "B08-19-lab-$name" -machine virt,highmem=off -cpu cortex-a15 \
  -accel tcg,thread=multi -smp 2 -m 512M -nodefaults -display none -monitor none -no-reboot \
  -kernel "$k/vmlinuz-6.1.0-50-armmp" -initrd "$W/vm/rootfs.cpio" \
  -append 'console=ttyAMA0,115200 rdinit=/lab/start net.ifnames=0 loglevel=4 panic=-1' \
  -netdev user,id=lab,restrict=on,ipv6=off,net=192.168.76.0/24,host=192.168.76.2,dhcpstart=192.168.76.10 \
  -device virtio-net-device,netdev=lab,mac=52:54:00:08:19:01 \
  -drive "file=$W/vm/roms.img,format=raw,if=none,id=romd" -device virtio-blk-device,drive=romd \
  -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-device,rng=rng0 \
  -serial "file:$out/console.log" -pidfile "$out/qemu.pid" >"$out/qemu.log" 2>&1 || echo "qemu exit=$?" >"$out/qemu.exit"
date -Is >"$out/end"
rm -f "$W/vm/rootfs.cpio" "$W/vm/roms.img"
echo "console log: $out/console.log ($(wc -l <"$out/console.log") lines); left-over VMs: $(pgrep -a qemu-system | grep -c B08-19-lab || true)"
