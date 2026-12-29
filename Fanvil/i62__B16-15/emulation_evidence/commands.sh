#!/usr/bin/env bash
# On Tsinghua: cd ~/lab_runs/B16-15 && bash out/commands.sh
# Makes a fresh run in out/. Retain a copy of prior logs if needed.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-15"
export BASE="$PWD" TMPDIR="$PWD/_work/tmp" XDG_CACHE_HOME="$PWD/_work/cache" PYTHONDONTWRITEBYTECODE=1
export GOCACHE="$BASE/_work/cache/go-build" GOTMPDIR="$TMPDIR" GOTELEMETRY=off
export KDIR="$HOME/datasets/kernels/arm_virt"
export PY="$HOME/.conda/envs/iotverify/bin/python"
umask 077
mkdir -p out
mkdir _work
mkdir "$TMPDIR" "$XDG_CACHE_HOME"
function list_run_vms {
  local rows
  rows=$(pgrep -a qemu-system) || { echo "pgrep status=$?"; return 0; }
  printf '%s\n' "$rows" | awk -v p="$BASE/_work/" 'index($0,p) {print; next} {print $1, "[unrelated QEMU, arguments omitted]"}'
}
function finish_run {
  cd "$BASE"
  if pgrep -a qemu-system | grep -F "$BASE/_work/"; then
    echo 'A VM in this run is still using _work. Check its PID before removal.' >&2
    return 1
  fi
  rm -rf -- "$BASE/_work"
  {
    date -Is
    sha256sum -c out/sample.sha256
    test ! -e _work && echo '_work absent'
    echo '$ pgrep -a qemu-system'
    list_run_vms
    if ! pgrep -a qemu-system | grep -F "$BASE/_work/"; then echo 'B16-15 QEMU count=0'; fi
  } > out/cleanup.txt
}
trap finish_run EXIT
trap 'exit 130' INT TERM HUP
{
  date -Is
  hostname
  pwd
  qemu-system-arm --version
  echo '$ pgrep -a qemu-system'
  list_run_vms
} >out/environment.txt
sha256sum sample.fw >out/sample.sha256
cat emu_boot_probe.py >/dev/null
binwalk sample.fw >out/binwalk.txt 2>&1
for off in 2296860 9976860 17423388; do
  unsquashfs -no-progress -processors 2 -offset "$off" -d "_work/fs$off" sample.fw >"out/unsquashfs-$off.log" 2>&1
done
"$PY" out/kernel_info.py >out/kernel.txt 2>&1
qemu-system-arm -machine help >out/arm-machines.txt
# Layout and first trial
{
  file sample.fw
  cat out/sample.sha256 out/binwalk.txt
  printf '\nfs2296860 => /\nfs9976860 => /customer\nfs17423388 => /config\n'
  for f in _work/fs2296860/{bin/busybox,bin/printctrl,sbin/getFirstEvent,sbin/post,webroot/cgi-bin/*} _work/fs9976860/bin/{I10V,egs_device_acc} _work/fs17423388/config_tool; do
    file "$f"
    readelf -h "$f"
    readelf -A "$f"
    readelf -d "$f" | grep NEEDED || :
  done
  ls -l _work/fs2296860/{sbin/init,usr/sbin/httpd}
  for d in _work/fs*; do
    echo "===== $d ====="
    (cd "$d" && find . -printf '%y %m %s %p %l\n' | LC_ALL=C sort)
  done
  echo '===== /customer/share/etc.tar.gz (list only) ====='
  tar -tzf _work/fs9976860/share/etc.tar.gz
} >out/layout.txt 2>&1
{
  sha256sum emu_boot_probe.py "$KDIR/vmlinuz-6.1.0-50-armmp"
  qemu-system-arm -machine help | grep -Ei 'sigmastar|infinity|virt ' || :
  grep -E '^CONFIG_(BRIDGE|VIRTIO_NET|VIRTIO_MMIO|DEVTMPFS|AEABI|VFP)=' "$KDIR"/config-6.1.0-50-armmp
} >>out/environment.txt
(
  cd "$HOME/IotAgentQemu"
  rc=0
  bwrap --ro-bind / / --bind "$BASE" "$BASE" --dev /dev --proc /proc --die-with-parent -- \
    "$PY" "$BASE/emu_boot_probe.py" --rootfs "$BASE/_work/fs2296860" --probe "GET /" --json "$BASE/out/boot.json" >"$BASE/out/boot.log" 2>&1 || rc=$?
  echo "emu_boot_probe.py status=$rc"
  echo '$ pgrep -a qemu-system'
  list_run_vms
) >out/boot.status
if pgrep -a qemu-system | grep -F "$BASE/_work/"; then exit 1; fi
# Repeat harness, preserving boot.json/log. Capture ss, raw curl and guest serial before shutdown.
: > out/probes.txt
(
  cd "$HOME/IotAgentQemu"
  rc=0
  bwrap --ro-bind / / --bind "$BASE" "$BASE" --dev /dev --proc /proc --die-with-parent -- \
    "$PY" "$BASE/out/capture_probe.py" --rootfs "$BASE/_work/fs2296860" --probe "GET /" --json "$BASE/out/harness.json" >"$BASE/out/harness.log" 2>&1 || rc=$?
  echo "capture_probe.py status=$rc"
  pgrep -a qemu-system | grep -F "$BASE/_work/" || echo 'No B16-15 VM'
) >out/harness.status
# Full system
if pgrep -a qemu-system | grep -F "$BASE/_work/"; then exit 1; fi
bash out/make_guest.sh
"$PY" out/full.py normal >out/normal.log 2>&1
# Simulated hardware event and factory upgrade page
if pgrep -a qemu-system | grep -F "$BASE/_work/"; then exit 1; fi
bash out/make_guest.sh post
"$PY" out/full.py post >out/post.log 2>&1
# Additional regular boot with separate br0 / eth0 NICs and I10V exit status
if pgrep -a qemu-system | grep -F "$BASE/_work/"; then exit 1; fi
bash out/make_guest.sh nic
"$PY" out/full.py nic >out/nic.log 2>&1
# Index and verify captured data before removing the work tree
"$PY" out/summarize.py >out/verification.txt
sha256sum -c out/sample.sha256
