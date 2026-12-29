#!/usr/bin/env bash
# On Tsinghua: bash ~/lab_runs/B05-15/out/commands.sh
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B05-15"
export LAB=$PWD TMPDIR=$PWD/_work/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$PWD/_work/cache
# The original run used out/ directly. Reruns preserve those artifacts.
sha256sum -c out/sample.sha256
mkdir _work || { echo "Refusing to reuse an existing _work directory" >&2; exit 1; }
export RESULT_DIR="out/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$RESULT_DIR"
echo "Results under $LAB/$RESULT_DIR"
finish_lab_run() {
  cd "$LAB" || return 1
  pgrep -a qemu-system | cut -d' ' -f1-2 >"$RESULT_DIR/qemu.after" || :
  if pgrep -a qemu-system | grep -E 'B05-15-(sysv|late|zimage)|/lab_runs/B05-15/_work/' >"$RESULT_DIR/qemu.ours"; then
    echo 'A lab VM is still present. Keeping its temporary files.' >&2
    return 1
  fi
  rm -rf -- "$LAB/_work"
  sha256sum -c "$RESULT_DIR/sample.sha256" >"$RESULT_DIR/integrity.txt"
  date -Is >"$RESULT_DIR/end.txt"
}
trap finish_lab_run EXIT
date -Is >${RESULT_DIR}/start.txt
sha256sum sample.fw > ${RESULT_DIR}/sample.sha256
sha256sum -c ${RESULT_DIR}/sample.sha256
pgrep -a qemu-system | cut -d' ' -f1-2 >${RESULT_DIR}/qemu.before || :
fw=_work/CV620-IP_CV620-NDI_Master_VHB124.bin
{
  file sample.fw
  7z l sample.fw
  7z x -y -o_work sample.fw
  file "$fw"
  sha256sum "$fw"
  od -Ax -tx1z -N 256 "$fw"
  HOME="$LAB/_work" binwalk "$fw"
} >${RESULT_DIR}/layout.txt 2>&1
tail -c +2707577 "$fw" > _work/root.ubi
{
  file _work/root.ubi
  ubireader_display_info _work/root.ubi
  ubireader_extract_files -o _work/ubi _work/root.ubi || echo "ubireader_extract_files rc=$?"
} >>${RESULT_DIR}/layout.txt 2>&1
# The UBI volume contains SquashFS despite the .ubifs extension.
img=_work/images/root.ubi/img-810634917_vol-rootfs.ubifs
root="$LAB/_work/rootfs"
{
  ubireader_extract_images -o _work/images _work/root.ubi
  file "$img"
  unsquashfs -s "$img"
  unsquashfs -no-progress -processors 4 -d "$root" "$img" || echo "unsquashfs rc=$?"
  echo '--- SquashFS original paths, owners, modes and links ---'
  unsquashfs -ll "$img"
} >>${RESULT_DIR}/layout.txt 2>&1
# Firmware files are inspected on the host and run only inside the VM.
(
  cd "$root"
  echo '--- Main binaries ---'
  ls -l sbin/init usr/sbin/httpd bin/sh lib/ld-linux.so.3
  for f in bin/busybox sbin/init.sysvinit opt/ipnc/{system_server,boa,smart_mount,bin/ipnc_rdk_mcfw.out} opt/lumens/{swwdt,lumensCore,lumensCms,upgrade} var/www/fw_upgrade/lumens_update.cgi; do
    file "$f"
    readelf -h "$f"
    readelf -A "$f"
    readelf -d "$f" | grep NEEDED || :
  done
  echo '--- Web pages ---'
  sha256sum var/www/{index.htm,en/login.html,fw_upgrade/MaintJ.htm}
) >>${RESULT_DIR}/layout.txt 2>&1
bash out/startup-evidence.sh >"$RESULT_DIR/startup.txt"
export GOCACHE="$LAB/_work/gocache" GOTMPDIR="$TMPDIR" GOPATH="$LAB/_work/gopath" XDG_CONFIG_HOME="$LAB/_work/config" GOFLAGS="-mod=readonly -p=4"
(
  cd ~/IotAgentQemu
  ~/.conda/envs/iotverify/bin/python "$LAB/emu_boot_probe.py" --help > "$LAB/${RESULT_DIR}/harness-help.txt"
  rc=0
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B05-15/emu_boot_probe.py --rootfs "$root" --probe "GET /" --json ~/lab_runs/B05-15/${RESULT_DIR}/boot.json > ~/lab_runs/B05-15/${RESULT_DIR}/boot.log 2>&1 || rc=$?
  echo "$rc" > "$LAB/${RESULT_DIR}/boot.exit"
)
# Separate trials, after harness shutdown.
if pgrep -a qemu-system | grep -F "$LAB/_work/" ; then exit 1; fi
kdir="$HOME/datasets/kernels/arm_virt"
mkdir -p _work/lab
cp "$kdir"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko _work/lab/
cp out/guest-boot.sh _work/lab/boot
cp out/guest-observe.sh _work/lab/observe.sh
dd if="$fw" of=_work/zImage iflag=skip_bytes,count_bytes skip=252088 count=2453524 bs=1M status=none
{
  date -Is
  qemu-system-arm --version
  file _work/zImage "$kdir"/vmlinuz-6.1.0-50-armmp
  sha256sum _work/zImage "$kdir"/vmlinuz-6.1.0-50-armmp _work/lab/*.ko
  qemu-system-arm -machine help
} >${RESULT_DIR}/platform.txt
python out/pack.py | gzip -1 > _work/initramfs.cpio.gz
# Initial -audiodev none,id=noaudio launch failed (zimage-audio-error.log); use the corrected -audio none.
# VExpress A15 has its RAM at the image's expected 0x80000000, but is not the TI board.
rc=0
timeout -k 3 10 qemu-system-arm -name B05-15-zimage -M vexpress-a15 -cpu cortex-a15 -accel tcg -m 512 -smp 1 -no-reboot -display none -monitor none -audio none -nic none -kernel _work/zImage -initrd _work/initramfs.cpio.gz -append 'console=ttyAMA0,115200 earlyprintk loglevel=8 rdinit=/lab/boot panic=-1' -serial file:${RESULT_DIR}/zimage-console.log >${RESULT_DIR}/zimage-qemu.log 2>&1 || rc=$?
echo "$rc" >${RESULT_DIR}/zimage.exit
if pgrep -a qemu-system | grep -F "$LAB/_work/" ; then exit 1; fi
python out/run-virt.py
# Second SysV pass: wait for runlevel 5 before manual Boa and a separate, static-only check.
if pgrep -a qemu-system | grep -F "$LAB/_work/" ; then exit 1; fi
{
  for m in "$root"/opt/ipnc/kermod/{cmemk,syslink}.ko; do
    file "$m"
    readelf -p .modinfo "$m" | grep vermagic
  done
  sha256sum "$root/var/www/en/maintenance.html"
} >>${RESULT_DIR}/layout.txt
sed '/^sleep 12/,$d' out/guest-observe.sh >_work/lab/observe.sh
cat out/late-observe.sh >>_work/lab/observe.sh
python out/pack.py | gzip -1 >_work/initramfs.cpio.gz
python out/run-virt.py --late
python out/summarize.py
cat "$RESULT_DIR/checks.txt"
# Additional observation during the original harness run, when PID 1846653 still owned the forward:
# curl -q -isS --noproxy '*' -H 'Host: 192.168.0.1' --max-time 4 http://127.0.0.1:38907/ >out/harness-curl.txt 2>&1
# The port is ephemeral. Do not replay that URL after shutdown.
