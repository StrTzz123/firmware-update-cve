#!/usr/bin/env bash
# 在 Tsinghua 执行。每次重放生成独立目录，保留首轮证据。
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-17/out/commands.sh'
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B10-17
umask 077
mkdir _work   # only a fresh work tree is ours to remove
base=$PWD
work=$base/_work
out=$(mktemp -d "$base/out/replay-XXXXXXXX")
printf 'Results: %s\n' "$out"
export B10_BASE="$base"
cp "$base/out/"{verify.py,unpack.py,harness_qemu.sh,probe.py,observe_harness.py,fullvm.py,lab-init,guest-observe.sh,devices.py,S034lab-post} "$out/"
export TMPDIR=$work/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$work/cache XDG_CONFIG_HOME=$work/config
export LC_ALL=C
umask 077
root=$work/fs/4294967295/rootfs
KDIR=$HOME/datasets/kernels/arm_virt
export GOCACHE=$work/go-cache GOTMPDIR=$TMPDIR GOMODCACHE=$work/gomod GOTELEMETRY=off GOENV=off GOPATH=$work/gopath
export IOT_QEMU_ARM=$out/harness_qemu.sh B10_OUT=$out
ulimit -c 0

assert_stopped() {
if pgrep -a qemu-system | grep -F -e 'B10-17-' -e "$base/_work/"; then
  echo 'B10-17 VM still running' >&2
  exit 2
fi
}
finish() {
  rc=$?
  trap - EXIT
  set +e
  cd "$base" || exit 2
  # Match the VM name plus this run's image path before sending a signal.
  pgrep -a qemu-system | grep -F 'B10-17-' | grep -F "$work/" | while read -r pid rest; do
    kill -TERM "$pid"
  done
  sleep 1
  pgrep -a qemu-system | grep -F -e 'B10-17-' -e "$work/" > "$out/qemu-after.txt"
  if [ -s "$out/qemu-after.txt" ]; then
    echo "Review $out/qemu-after.txt" >&2
    exit 2
  fi
  sha256sum -c "$out/sample.sha256" > "$out/integrity.txt" || rc=1
  rm -rf -- "$work"
  test ! -e "$work" || rc=1
  exit "$rc"
}
assert_stopped
trap finish EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
sha256sum -c "$base/out/sample.sha256"
sha256sum sample.fw >"$out/sample.sha256"
# Read emu_boot_probe.py before execution. Early outcomes may be printed without a JSON file.
cat emu_boot_probe.py > /dev/null
binwalk sample.fw > "$out/binwalk.txt" 2>&1
grep -qE '^2659664 +0x289550 +UBI' "$out/binwalk.txt"
tail -c +2659665 sample.fw > "$work/fs.ubi"
ubireader_display_info "$work/fs.ubi" >"$out/ubi.txt" 2>&1
ubireader_extract_files -o _work/fs _work/fs.ubi > "$out/extract.log" 2>&1
# The ordinary extraction records mknod warnings. Redo it without chown to restore modes.
mv "$work/fs" "$work/fs-first"
python "$out/unpack.py" -k -o "$work/fs" "$work/fs.ubi" >"$out/extract_modes.log" 2>&1
test -x "$root/bin/busybox"
(
  file sample.fw
  sha256sum sample.fw
  cat "$out/binwalk.txt" "$out/ubi.txt" "$out/extract_modes.log"
  echo "Offset 256, zImage (kernel partition incl. padding)"
  dd if=sample.fw of="$work/zImage" iflag=skip_bytes,count_bytes skip=256 count=2659408 bs=1M status=none
  file "$work/zImage"
  cd "$root"
  echo "etc/product"; cat etc/product
  for f in bin/busybox sbin/init usr/sbin/httpd usr/bin/XGUI usr/bin/post sbin/udevd webroot/cgi-bin/webconfig webroot/cgi-bin/ota-upgrade-cgi; do
    echo "===== $f ====="; file "$f"; file -L "$f"; readelf -h "$f"; readelf -A "$f"; readelf -l "$f" | grep 'interpreter' || true
  done
  echo "===== rootfs (mode, size, name, symlink target) ====="
  find . -printf '%M %s %p %l\n' | sort
  for f in userdata.tar.gz resource.tar.gz; do echo "===== $f ====="; tar -tzf "$f"; done
) > "$out/layout.txt" 2>&1

# Primary run with the supplied script, then an instrumented repeat for serial output and guest netstat.
chmod 700 "$out/harness_qemu.sh"
: > "$out/harness.pids"; : > "$out/harness.argv"
(
  cd ~/IotAgentQemu || exit 1
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-17/emu_boot_probe.py --rootfs "$root" --probe "GET /" --json "$out/boot.json"
) >"$out/boot.log" 2>&1 && rc=0 || rc=$?
echo "$rc" > "$out/boot.exit"
if [ ! -e "$out/boot.json" ]; then
  python -m json.tool "$out/boot.log" >"$work/early.json" 2>/dev/null && cp "$work/early.json" "$out/boot.json" || :
fi
assert_stopped
(
  cd ~/IotAgentQemu
  ~/.conda/envs/iotverify/bin/python "$out/observe_harness.py" --rootfs "$root" --probe 'GET /' --json "$out/observed.json"
) >"$out/observed.log" 2>&1 && rc=0 || rc=$?
echo "$rc" > "$out/observed.exit"
assert_stopped

# OEM kernel compatibility check on virt (no network); a timeout is recorded.
mkdir -p "$out/oem"
qemu-system-arm -machine help > "$out/oem/machines.txt"
qemu-system-arm --version > "$out/qemu-version.txt"
sha256sum "$KDIR"/vmlinuz-* "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko >"$out/host-kernel.sha256"
(
  set -x
  timeout -k 3s 15s qemu-system-arm -name B10-17-oem -no-user-config -nodefaults -display none -monitor none -serial stdio -no-reboot -accel tcg -M virt,highmem=off -cpu cortex-a15 -m 512M -smp 1 -kernel "$work/zImage" -append 'console=ttyAMA0,115200 earlyprintk loglevel=8 panic=-1' -nic none </dev/null > "$out/oem/console.log"
) 2>"$out/oem/qemu.log" && rc=0 || rc=$?
echo "$rc" > "$out/oem/exit.txt"
assert_stopped
(
 cd "$root"
 echo '=== boot inputs and vendor scripts (selected lines) ==='
 printf 'Regular files: '; find . -type f -printf . | wc -c
 printf 'Symlinks: '; find . -type l -printf . | wc -c
 printf 'Directories: '; find . -type d -printf . | wc -c
 sha256sum bin/busybox usr/bin/XGUI usr/bin/post webroot/index.html
 echo '/etc/inittab'; grep -n '^[^#]' etc/inittab
 echo '/etc/rc.d'; ls -l etc/rc.d/S*
 echo '/etc/init.d/udev'; nl -ba etc/init.d/udev | sed -n '14,29p'
 echo '/etc/init.d/network'; grep -nE 'ifconfig (lo|eth0)|route add' etc/init.d/network
 echo '/etc/init.d/onephone_apps'; nl -ba etc/init.d/onephone_apps | sed -n '277,294p'
 echo '/etc/init.d/nvdata and /etc/init.d/userdata'; grep -nE '(^mtdnum|^ +mount -t jffs2)' etc/init.d/nvdata etc/init.d/userdata
 echo '/webroot/index.html'; cat webroot/index.html
) >"$out/boot-inputs.txt"
python - <<'PY' > "$out/oem/kernel-info.txt"
from pathlib import Path
import re,zlib
fw=Path('sample.fw').read_bytes()
print('Product header:',fw[49:68],fw[188:216])
data=zlib.decompress(fw[18047:],31)
print('Unpacked kernel bytes',len(data))
for item in re.findall(rb'[ -~]{8,}',data):
    if re.search(rb'^Linux version |^Broadcom BCM|^BCM911188|^BCM11188|^BCMRING|^Kernel command line:|^bcmring[ -]',item,re.I):
        print(item[:192].decode())
PY

# Three sequential initramfs boots: vendor rcS, volatile storage, simulated POST key.
mkdir -p "$work/overlay/lab"
cp "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$work/overlay/lab/"
install -m 755 "$out/lab-init" "$work/overlay/lab-init"
install -m 755 "$out/guest-observe.sh" "$work/overlay/lab/observe"
pack_guest() {
  local tag=$1
  (
    cd "$root"
    find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc -R 0:0
    cd "$work/overlay"
    find . -mindepth 1 -print0 | LC_ALL=C sort -z | cpio --null -o -H newc -R 0:0
    python "$out/devices.py"
  ) > "$work/$tag.cpio" 2> "$out/pack-$tag.log"
}
pack_guest normal
python "$out/fullvm.py" normal
assert_stopped
# Supply volatile volumes on a guest-only layer and record the application exit status.
mkdir -p "$work/overlay/etc/init.d"
for f in nvdata userdata; do
  sed -E 's/^([[:space:]]*)mount -t jffs2 \$mtdblock /\1mount -t tmpfs tmpfs /' "$root/etc/init.d/$f" > "$work/overlay/etc/init.d/$f"
done
sed 's/^[[:space:]]*XGUI \&[[:space:]]*$/              ( XGUI; echo "LAB XGUI exit=$?" ) \&/' "$root/etc/init.d/onephone_apps" > "$work/overlay/etc/init.d/onephone_apps"
chmod 755 "$work/overlay/etc/init.d/"*
(
  for f in nvdata userdata onephone_apps; do
    diff -u "$root/etc/init.d/$f" "$work/overlay/etc/init.d/$f" || test $? = 1
  done
) > "$out/storage.patch"
pack_guest storage
python "$out/fullvm.py" storage
assert_stopped
mkdir -p "$work/overlay/etc/rc.d"
install -m 755 "$out/S034lab-post" "$work/overlay/etc/rc.d/S034lab-post"
pack_guest post
python "$out/fullvm.py" post
assert_stopped
# Convenience copies for the POST run. Individual HTTP streams are in post/.
cp "$out/post/console.log" "$out/console.log"
cp "$out/post/netstat.txt" "$out/netstat.txt"
cp "$out/post/ifconfig.txt" "$out/ifconfig.txt"
cat "$out/post/root-8080.http" "$out/post/top-8080.http" > "$out/probes.txt"
# Evaluate against the successful baseline. A mismatch leaves raw results in the replay directory.
python "$out/verify.py" > "$out/verification.txt"
