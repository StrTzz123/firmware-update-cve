#!/usr/bin/env bash
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B02-23"
B=$PWD
W=$B/_work
# Replay to a fresh subdirectory. Leave the original logs intact.
S=$B/out
echo '9d16e71bf42f5dcc29e6cf88e2b2d1d0eace773a50acc4ed66b762adaf0ac715  sample.fw' | sha256sum -c -
if [[ -e "$W" || -L "$W" ]]; then echo "$W already exists" >&2; exit 1; fi
O=$(mktemp -d "$S/replay-XXXXXXXX")
echo "Replay output: $O"
cp "$S"/{unpack.py,packages.sha256,guest-init.sh,guest-compat.sh,guest-final.sh,guest-run.sh,run_virt.py,login-check.sh,ports.py,collect.py,finish.sh} "$O/"
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config PYTHONDONTWRITEBYTECODE=1
export GOCACHE=$W/gocache GOTMPDIR=$TMPDIR
export LC_ALL=C.UTF-8
mkdir "$W"
trap 'bash "$O/finish.sh"' EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$GOCACHE" "$W/home"
{
  date -Is
  hostname
  pwd
  sha256sum sample.fw
  file sample.fw
  echo '$ pgrep -a qemu-system'
  pgrep -a qemu-system | grep -F "$B/" || echo "no B02-23 processes"
  7z l sample.fw
  7z x -o"$W/zip" sample.fw
  for f in "$W"/zip/*.udx; do
    file "$f"
    sha256sum "$f"
    od -Ax -tx1z -N 192 "$f"
    HOME="$W/home" binwalk "$f" || echo "binwalk rc=$?"
  done
} >"$O/layout.txt" 2>&1
R=$W/rootfs
{
  python "$O/unpack.py"
  echo '=== Staged file manifest (paths relative to rootfs) ==='
  (cd "$R"; find . -type f -printf '%m %s %p\n' | sort)
  file "$W/zImage" "$W/Image" "$R/tmp/uImage_orig12"
  HOME="$W/home" binwalk "$W/Image" || echo "binwalk rc=$?"
  for f in "$R"/myapp/* "$R"/bin/busybox "$R"/usr/bin/setsid "$R"/sbin/miniupnpd "$R"/usr/sbin/usb_modeswitch; do
    file "$f"
    readelf -h "$f"
    readelf -l "$f" | grep -F 'Requesting program interpreter' || :
    readelf -d "$f" | grep 'NEEDED' || :
    readelf -A "$f" | head -25
  done
  echo '=== rcS ==='
  cat "$R/etc/init.d/rcS"
  echo '=== Check supplied paths before any emulator additions ==='
  for p in /init /sbin/init /bin/sh /lib/ld-uClibc.so.0 /usr/run /komod/load3518 /etc/fstab /usr/wpa_supplicant.tar /usr/openssl.tar /web/en/index.asp; do
    if test -e "$R$p"; then echo "present $p"; else echo "missing $p"; fi
  done
} >>"$O/layout.txt" 2>&1
(
  cd "$HOME/IotAgentQemu"
  rc=0
  ~/.conda/envs/iotverify/bin/python "$B/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
  echo "$rc" > "$O/boot.exit"
  if [[ ! -s "$O/boot.json" ]] && python -m json.tool "$O/boot.log" >/dev/null; then
    cp "$O/boot.log" "$O/boot.json"
  fi
)
KDIR="$HOME/datasets/kernels/arm_virt"
K="$KDIR/vmlinuz-6.1.0-50-armmp"
{
  qemu-system-arm --version
  file "$K"
  sha256sum "$K"
  strings -a "$W/Image" | grep -i 'hi3518' || :
  echo '=== qemu-system-arm -machine help ==='
  qemu-system-arm -machine help
  echo '=== ARM virt module set ==='
  ls -l "$KDIR/modules"
} >> "$O/layout.txt" 2>&1
Q=(qemu-system-arm -accel tcg -smp 1 -m 256M -cpu cortex-a15 -nodefaults -display none -monitor none -no-reboot)
# Run each foreground guest with an independent serial log and a time limit.
try_vm() {
  local name=$1 rc=0
  shift
  local args=("${Q[@]}" -serial "file:$O/console.$name.log" -nic none "$@")
  printf '%q ' timeout -k 4s 16s "${args[@]}" > "$O/qemu.$name.log"
  echo >> "$O/qemu.$name.log"
  timeout -k 4s 16s "${args[@]}" >> "$O/qemu.$name.log" 2>&1 || rc=$?
  echo "rc=$rc" >> "$O/qemu.$name.log"
}
if [[ ${1:-} != --final-only ]]; then
try_vm vendor -M vexpress-a15 -kernel "$W/zImage" -append 'console=ttyAMA0,115200 earlyprintk loglevel=8 panic=-1'
# Only add a conventional symlink for the BusyBox init applet in this pass.
mkdir "$W/native"
cp -a "$R/." "$W/native/"
mkdir -p "$W/native"/{dev,proc,sys,run}
ln -s bin/busybox "$W/native/init"
fi
make_cpio() {
  (cd "$1"; find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 2>"$O/cpio.$2.log" | gzip -n -1 >"$W/$2.cpio.gz")
}
if [[ ${1:-} != --final-only ]]; then
make_cpio "$W/native" native
try_vm native -M virt -kernel "$K" -initrd "$W/native.cpio.gz" -append 'console=ttyAMA0,115200 rdinit=/init loglevel=7 panic=-1'
try_vm hisi -M vexpress-a15 -audio none -kernel "$W/zImage" -append 'console=ttyAMA0,115200 earlyprintk loglevel=8 panic=-1'
fi
mkdir -p "$W/pkgs"
(
  cd "$W/pkgs"
  base=https://archive.openwrt.org/chaos_calmer/15.05.1/kirkwood/generic/packages/base
  while read -r hash f; do
    if [[ "$f" == bb.deb ]]; then
      url='https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armel.deb'
    else
      url="$base/$f"
    fi
    echo "$url"
    if [[ ! -s "$f" ]]; then curl -q -fsSL --retry 2 --connect-timeout 10 --max-time 60 "$url" -o "$f"; fi
  done < "$O/packages.sha256"
  sha256sum -c "$O/packages.sha256"
  dpkg-deb -x bb.deb "$W/bb"
  mkdir "$W/libs"
  for f in *.ipk; do
    tar -xOzf "$f" ./data.tar.gz | tar -xzvf - -C "$W/libs"
  done
  file "$W/bb/bin/busybox"
  find "$W/libs" -type f -exec file {} +
) >"$O/runtime.log" 2>&1
V=$W/virt
mkdir -p "$V"
cp -a "$R/." "$V/"
cp -a "$W/libs/." "$V/"
mkdir -p "$V"/{lab/bin,dev,sys,proc,run,var/run,tmp,config,myapp,root,etc,dev/pts}
cp "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$V/lab/"
install -m 755 "$W/bb/bin/busybox" "$V/lab/busybox"
ln -s busybox "$V/bin/sh"
install -m 755 "$O/guest-init.sh" "$V/init"
if [[ ${1:-} != --final-only ]]; then
  make_cpio "$V" virt
  python "$O/run_virt.py" first
fi
# BusyBox provided by sample.fw as PID 1. The supplemental inittab calls the lab driver.
rm "$V/init"
ln -s bin/busybox "$V/init"
printf '%s\n' '::sysinit:/lab/boot' >"$V/etc/inittab"
install -m 755 "$O/guest-compat.sh" "$V/lab/boot"
if [[ ${1:-} != --final-only ]]; then
  make_cpio "$V" virt
  python "$O/run_virt.py" compat
fi
install -m 755 "$O/guest-final.sh" "$V/lab/boot"
install -m 755 "$O/guest-run.sh" "$V/usr/run"
cp "$KDIR/modules/virtio_console.ko" "$V/lab/"
cmp "$R/etc/init.d/rcS" "$V/etc/init.d/rcS"
cmp "$R/bin/busybox" "$V/bin/busybox"
make_cpio "$V" virt
python "$O/run_virt.py"
python "$O/ports.py"
python "$O/collect.py"
