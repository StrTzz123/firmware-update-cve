#!/usr/bin/env bash
# On the remote host only: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-25/out/commands.sh'
# Original stages: install1 -> disk1 (e1000) -> disk2 (dual igb, QEMU error)
# -> disk3 (e1000e, GRUB) -> serial1 (e1000e, installed kernel + serial console).
# Replays use a fresh directory prefix, preserving the original evidence.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-25"
B=$PWD
P=$HOME/.conda/envs/iotverify/bin/python
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$B/_work/tmp" XDG_CACHE_HOME="$B/_work/cache"
tag=run-$(date -u +%Y%m%d%H%M%S)-$$
log=$B/out/$tag
mkdir "$log"
sha256sum -c out/sample.before.sha256
mkdir _work  # exclusive, never take over or delete someone else's workspace
runner=
active=
qcheck() {
  pgrep -a qemu-system | awk '{print $1,$2,($0 ~ /-name B08-25-compat([ ,]|$)/ ? "B08-25-compat":"")}' || true
}
cleanup() {
  set +e
  if [[ -n "$runner" ]]; then
    if [[ -d "$B/out/$active" ]]; then touch "$B/out/$active/stop"; fi
    wait "$runner"
  fi
  qcheck >"$log/qemu.after"
  sha256sum sample.fw >"$log/sample.after.sha256"
  if [[ ! -e _work/qemu.pid ]] && ! grep -q 'B08-25-compat' "$log/qemu.after"; then
    rm -rf -- "$B/_work"
  else
    echo 'Check the saved PID and qemu.after before removing working files.' >&2
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
mkdir -p _work/{tmp,cache,rootfs,package}
qcheck >"$log/qemu.before"
"$P" emu_boot_probe.py --help >"$log/probe-help.txt" 2>&1
7z x -y -o_work/iso sample.fw >"$log/unpack.log" 2>&1
xz -dc _work/iso/images/initrd.img >_work/initrd
cpio -itv --quiet <_work/initrd >"$log/initrd.list" 2>"$log/initrd-list.err"
# These are the only device nodes in this sample. They remain in the boot image.
(cd _work/rootfs && cpio -idm --no-preserve-owner --no-absolute-filenames --quiet 'dev/pts' 'dev' '[!d]*' <../initrd) >>"$log/unpack.log" 2>&1
tar -tzvf _work/rootfs/root/panabit.tgz >"$log/panabit.list"
tar --no-same-owner -xzf _work/rootfs/root/panabit.tgz -C _work/package
xz -dc _work/rootfs/boot/initrd.img-5.4.119 | cpio --quiet -itv >"$log/installed-initrd.list"
cmp _work/rootfs/boot/vmlinuz-5.4.119 _work/iso/kernel/vmlinuz-5.4.119
{
  sha256sum sample.fw; file sample.fw; 7z l sample.fw
  cat _work/iso/boot/{grub/grub,syslinux/syslinux}.cfg
  file _work/iso/{images/*,kernel/*} _work/initrd _work/rootfs/{init,sbin/xinstall,etc/rc.local,root/panabit.tgz} _work/package/*/bin/ipectrl
  for elf in _work/rootfs/{sbin/init,bin/bash} _work/package/*/bin/{panaos,ipe_httpd}; do
    file "$elf"; readelf -h "$elf"
  done
  cat "$log"/{initrd.list,panabit.list}
  echo '--- /boot/initrd.img-5.4.119 ---'
  cat "$log/installed-initrd.list"
} >"$log/layout.txt"
rc=0
(cd "$HOME/IotAgentQemu" && "$P" "$B/emu_boot_probe.py" --rootfs "$B/_work/rootfs" --probe "GET /" --json "$log/boot.json") >"$log/boot.log" 2>&1 || rc=$?
echo "$rc" >"$log/boot.exit"
if [[ ! -e "$log/boot.json" ]] && "$P" -m json.tool "$log/boot.log" >/dev/null; then cp "$log/boot.log" "$log/boot.json"; fi
grep -q UnsupportedArch "$log/boot.log" || { echo "Probe outcome differs, see $log/boot.log"; exit 1; }
bash out/make-initrd.sh
"$P" out/run_vm.py install "$tag-install1" e1000
grep -aFq 'successfully installed' "out/$tag-install1/console.log"
boot_guest() {
  local mode=$1 nic=$2 label=$3
  active=$tag-$label
  local uart=out/$active/ttyS2.log
  "$P" out/run_vm.py "$mode" "$active" "$nic" &
  runner=$!
  for _ in $(seq 1 110); do
    if [[ -s "$uart" ]] && grep -aq 'cfgload=1' "$uart" && grep -aq 'ipe_httpd' "$uart"; then break; fi
    kill -0 "$runner" 2>/dev/null || break
    sleep 1
  done
  grep -aq 'cfgload=1' "$uart"
  "$P" out/inspect_vm.py "$active" probe
  if [[ "$label" != disk1 ]]; then
    "$P" out/login_page.py "$active"
    "$P" out/check_page.py "$active"
    for _ in $(seq 1 135); do
      grep -aq '^--- END OBSERVER' "$uart" && break
      sleep 1
    done
  fi
  "$P" out/inspect_vm.py "$active" reboot
  wait "$runner"
  runner=
}
boot_guest disk e1000 disk1
sed -n 's/^BOOT_IMAGE=[^ ]* //p' "out/$tag-disk1/ttyS2.log" | head -1 >_work/cmdline
grep -q '^root=UUID=' _work/cmdline
# The original dual igb topology failed during PCI device creation. Keep its exit and stderr.
"$P" out/run_vm.py disk "$tag-disk2" igb || echo "dual igb returned $? (see out/$tag-disk2/qemu.stderr)"
boot_guest disk e1000e disk3
boot_guest serial e1000e serial1
"$P" out/collate.py "$log" "$tag-install1" "$tag-disk1" "$tag-disk3" "$tag-serial1"
sha256sum -c out/sample.before.sha256
echo "Replay summary in $log and raw logs under out/$tag-*"

