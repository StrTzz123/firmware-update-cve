#!/usr/bin/env bash
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B12-09"
base=$PWD
w=$base/_work
# 从服务器执行 bash out/commands.sh。结果写入全新子目录，原始记录保持不变。
# 默认复现工具探测、带日志复跑以及最终整机启动。传入 --trials 同时按顺序重跑中间对照。
mode=${1:-normal}
case "$mode" in normal|--trials|--firmware-only|--extract-only) ;; *) exit 2 ;; esac
src=$base/out
o="$src/replay-$(date +%Y%m%d-%H%M%S)-${BASHPID}"
py=$HOME/.conda/envs/iotverify/bin/python
mkdir "$o"
mkdir "$w"
echo "Logs in $o"
# 仅匹配这次任务的路径，避免干扰其他作业。
running_vm() { pgrep -a qemu-system | grep -F "$base/" || :; }
check_stopped() {
  running_vm > "$o/pgrep.after-$1.txt"
  if test -s "$o/pgrep.after-$1.txt"; then echo "VM still running" >&2; return 1; fi
}
finish_job() {
  cd "$base"
  running_vm > "$o/pgrep.final.txt"
  if test -s "$o/pgrep.final.txt"; then
    echo "VM still running, retained _work for inspection" >&2
    return 1
  fi
  rm -rf -- "$base/_work"
  sha256sum -c "$src/sample.sha256" > "$o/integrity.txt"
  date -Is >> "$o/timeline.txt"
}
trap finish_job EXIT
cp "$src"/{arm_vm.py,capture.py,init.sh,observe*.sh,flash*.c} "$o/"
sha256sum -c "$src/sample.sha256"
sha256sum emu_boot_probe.py > "$o/tool.sha256"
export TMPDIR="$w/tmp" XDG_CACHE_HOME="$w/cache" PYTHONDONTWRITEBYTECODE=1
mkdir "$TMPDIR" "$XDG_CACHE_HOME"
ulimit -c 0
date -Is > "$o/timeline.txt"
sha256sum sample.fw > "$o/sample.sha256"
running_vm > "$o/pgrep.before.txt"
test ! -s "$o/pgrep.before.txt"
7z l sample.fw > "$o/archive.txt"
7z x -o"$w" sample.fw ap918_g1719_3fb086fe63_149.all >> "$o/archive.txt"
fw=$w/ap918_g1719_3fb086fe63_149.all
{ file "$fw"; od -Ax -tx1z -N256 "$fw"; binwalk "$fw"; } > "$o/binwalk.txt" 2>&1
dd if="$fw" of="$w/image.ubi" bs=64 skip=1 status=none
ubireader_display_info "$w/image.ubi" > "$o/ubi.txt" 2>&1
ubireader_extract_images -o "$w/vols" "$w/image.ubi" >> "$o/ubi.txt" 2>&1
root="$w/rootfs"
squash=("$w"/vols/image.ubi/*_vol-ubi_rootfs.ubifs)
unsquashfs -s "$squash" > "$o/squashfs.txt" 2>&1
unsquashfs -no-progress -processors 2 -d "$root" "$squash" >> "$o/squashfs.txt" 2>&1 || { rc=$?; echo "unsquashfs rc=$rc" >> "$o/squashfs.txt"; test "$rc" = 2; }
{
  cat "$o/sample.sha256" "$o/archive.txt" "$o/binwalk.txt"
  file "$w"/vols/image.ubi/*
  cat "$o/squashfs.txt"
  cd "$root"
  for f in init sbin/init sbin/procd bin/busybox bin/goahead usr/sbin/uhttpd sbin/ralink_init sbin/nvram_daemon bin/dray_fwup sbin/sysupgrade sbin/upgraded; do
    file "$f"
    if file -L "$f" | grep -q ELF; then readelf -h "$f"; fi
  done
  echo '--- SquashFS inventory including device nodes ---'
  unsquashfs -lln "$squash"
} > "$o/layout.txt" 2>&1
cd "$base"

if [ "$mode" = --extract-only ]; then exit 0; fi
if [ "$mode" != --firmware-only ]; then
export GOCACHE="$w/gocache" GOMODCACHE="$w/gomod" GOPATH="$w/go" GOTELEMETRY=off XDG_CONFIG_HOME="$w/config" GOMAXPROCS=4
cd "$HOME/IotAgentQemu"
"$py" "$base/emu_boot_probe.py" --help > "$o/help.txt" 2>&1
echo "$(date -Is) emu_boot_probe start" >> "$o/timeline.txt"
rc=0
"$py" "$base/emu_boot_probe.py" --rootfs "$root" --probe "GET /" --json "$o/boot.json" > "$o/boot.log" 2>&1 || rc=$?
echo "$(date -Is) emu_boot_probe exit=$rc" >> "$o/timeline.txt"
cd "$base"
check_stopped probe
cd "$HOME/IotAgentQemu"
echo "$(date -Is) harness repeat with logging" >> "$o/timeline.txt"
rc=0
"$py" "$o/capture.py" --rootfs "$root" --probe "GET /" --json "$o/capture.json" > "$o/capture.log" 2>&1 || rc=$?
echo "$(date -Is) harness repeat exit=$rc" >> "$o/timeline.txt"
cd "$base"
check_stopped capture
fi
kernel_dir="$HOME/datasets/kernels/arm_virt"
root="$w/rootfs"
{
  date -Is
  uname -srmo
  qemu-system-arm --version
  qemu-system-arm -machine help | grep -iE 'ipq40|^virt +|qualcomm' || :
  sha256sum "$kernel_dir"/vmlinuz-6.1.0-50-armmp "$kernel_dir"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko
  grep -E 'CONFIG_(VIRTIO_MMIO|MTD_RAM|MTD=|MTD_BLOCK|SERIAL_AMBA_PL011|VIRTIO=|BRIDGE=)' "$kernel_dir"/config-6.1.0-50-armmp
  file "$w"/vols/image.ubi/*-kernel.ubifs
  strings "$w"/vols/image.ubi/*-kernel.ubifs | grep -E '^ARM OpenWrt|^Qualcomm Technologies, Inc. IPQ40|^config@ap\.'
  cd "$root"
  cat etc/openwrt_release
  grep -E '^(lan_ipaddr|lan_netmask|HTTP_ServerPort|HTTPS_ServerPort)=' etc_ro/Wireless/RT2860AP/RT2860_default_vlan
  grep -E '^lan_if="br0"' sbin/global.sh
  grep -E 'board_pid_918|0x9010|CONFIG_MODEL=AP918' sbin/config.sh
  cat init etc/inittab
  echo
  ls -l etc/rc.d/S99drayRC
  cat etc/init.d/drayRC
  grep -nE 'mount_data|dray_hw|auto_loader_upgrade' etc/init.d/boot
  grep -nE 'nand_data|Data section attach failed' usr/sbin/draytek_mount_data.sh
} > "$o/platform.txt" 2>&1
cd "$base"
mkdir -p "$w/extra/b12"
cp "$kernel_dir"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$w/extra/b12/"
cp "$o"/{init,observe}.sh "$w/extra/b12/"
chmod +x "$w"/extra/b12/*.sh
# Create newc records for /dev/console and /dev/null without mknod on the server.
"$py" - <<'PY'
from pathlib import Path
def record(name,ino,mode,major,minor):
    name=name.encode()+b'\0'
    fields=[ino,mode,0,0,1,0,0,0,0,major,minor,len(name),0]
    b=b'070701'+b''.join(b'%08x'%i for i in fields)+name
    return b+b'\0'*(-len(b)%4)
Path('_work/console.cpio').write_bytes(record('dev/console',1,0o020600,5,1)+record('dev/null',2,0o020666,1,3)+record('TRAILER!!!',0,0,0,0))
PY

# 固件原件保持只读。/b12 与两个 dev 节点由独立的 cpio 段组成。
run_firmware() {
  local stage=$1 observer=$2
  check_stopped "before-$stage"
  cp "$o/$observer" "$w/extra/b12/observe.sh"
  chmod +x "$w/extra/b12/observe.sh"
(
  cd "$root"
  find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet
  cat "$w/console.cpio"
  cd "$w/extra"
  find b12 -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet
) | gzip -1n > "$w/firmware.cpio.gz"
  echo "$(date -Is) $stage init start" >> "$o/timeline.txt"
  "$py" "$o/arm_vm.py" "$stage" > "$o/$stage-run.log" 2>&1
  echo "$(date -Is) $stage init stop" >> "$o/timeline.txt"
  check_stopped "$stage"
}
# 早期试验 initial-trial 缺 /dev/null，已由下列 firmware 版本修复。
# 该次曾用 _work/native.pid 和 pgrep 核实归属后手动发送 SIGTERM。
if [ "$mode" = --trials ]; then
  run_firmware firmware observe.sh
  run_firmware ram observe-ram.sh
  run_firmware compat observe-compat.sh
fi
clang --target=arm-linux-gnueabi -march=armv7-a -mfloat-abi=soft -fPIC -O2 -nostdlib -fno-stack-protector -fuse-ld=lld -shared -Wl,--hash-style=sysv,-soname,flash.so -o "$w/extra/b12/flash.so" "$o/flash.c"
{ file "$w/extra/b12/flash.so"; readelf -h "$w/extra/b12/flash.so"; readelf -Ws "$w/extra/b12/flash.so"; } > "$o/flash-build.txt"

if [ "$mode" = --trials ]; then
  run_firmware flash observe-flash.sh
  run_firmware lan observe-lan.sh
fi
clang --target=arm-linux-gnueabi -march=armv7-a -mfloat-abi=soft -fPIC -O2 -nostdlib -fno-stack-protector -fuse-ld=lld -shared -Wl,--hash-style=sysv,-soname,flash.so -o "$w/extra/b12/flash.so" "$o/flash-board.c"
{ file "$w/extra/b12/flash.so"; readelf -h "$w/extra/b12/flash.so"; readelf -Ws "$w/extra/b12/flash.so"; } > "$o/flash-board-build.txt"
if [ "$mode" = --trials ]; then run_firmware web observe-web.sh; fi
run_firmware nics observe-nics.sh
