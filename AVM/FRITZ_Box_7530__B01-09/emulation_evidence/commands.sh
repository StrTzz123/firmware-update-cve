#!/usr/bin/env bash
# Run on Tsinghua. From the client use
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B01-09/out/commands.sh'
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B01-09"
umask 077
B=$PWD
W=$B/_work
mkdir "$W" || { echo "Existing _work, stopping to preserve it" >&2; exit 1; }
O=$(mktemp -d "$B/out/replay-XXXXXXXX")
echo "Logs in $O"
cp "$B"/out/{guest-init.sh,run_vm.py,board.sh,factory.sh,lan.sh,probe-ip.sh,summarize.py} "$O/"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_RUNTIME_DIR="$W/run" LC_ALL=C
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_RUNTIME_DIR"
finish() {
  pgrep -a qemu-system | grep -F -- "$W/" > "$O/pgrep-matching.txt" || :
  if [[ -s "$O/pgrep-matching.txt" ]]; then
    echo "A VM still references $W, preserving it for inspection" >&2
    return 1
  fi
  rm -rf -- "$W"
  sha256sum -c "$O/sample.sha256" > "$O/integrity.txt"
}
sha256sum sample.fw > "$O/sample.sha256"
trap finish EXIT
sed -n '1,260p' emu_boot_probe.py


mkdir -p "$W/pkg"
tar --no-same-owner -xf sample.fw -C "$W/pkg"
(
  date -Is; sha256sum sample.fw; file sample.fw; tar -tvf sample.fw
  cd "$W/pkg"
  cat var/content var/version
  file var/*update var/tmp/*.image
  for f in var/tmp/*.image; do echo "$f"; od -Ax -tx1 -N96 "$f"; done
  readelf -h var/tzupdate
) > "$O/layout.txt" 2>&1

F="$W/pkg/var/tmp/filesystem.image"
R="$W/rootfs"
unsquashfs -s "$F" >> "$O/layout.txt"
unsquashfs -ll "$F" >> "$O/layout.txt"
rc=0
unsquashfs -no-progress -processors 4 -d "$R" "$F" > "$O/extract.log" 2>&1 || rc=$?
echo "unsquashfs exit=$rc" >> "$O/extract.log"
test -d "$R/bin"

(
  cd "$R"
  ls -ld sbin/init bin/sh lib/ld-uClibc* usr/www/* 
  for f in bin/busybox sbin/init bin/supervisor bin/avmipcd bin/configd usr/bin/ctlmgr; do
    echo "=== $f ==="
    file -L "$f"; readelf -h "$f"; readelf -A "$f"; readelf -d "$f" | grep NEEDED || :
  done
  cat etc/inittab
) >> "$O/layout.txt" 2>&1

rc=0
(cd "$HOME/IotAgentQemu" && "$HOME/.conda/envs/iotverify/bin/python" "$B/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || rc=$?
echo "$rc" > "$O/boot.exit"
if [ ! -s "$O/boot.json" ] && python -m json.tool "$O/boot.log" >/dev/null; then cp "$O/boot.log" "$O/boot.json"; fi

K="$HOME/datasets/kernels/arm_virt"
export B W O K
(
  cd "$R"
  for f in usr/bin/scgi_server lib/libwebsrv.so.2; do file -L "$f"; readelf -h "$f"; done
  ls -ld lib/modules/*
  cat etc/boot.d/1 etc/boot.d/core/head lib/systemd/system/{avmipcd,ctlmgr,scgi_server}.service
  qemu-system-arm --version
  sha256sum "$K"/vmlinuz* "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko
) >> "$O/layout.txt" 2>&1
# Keep the temporary parent private, preserve vendor permissions inside the initramfs.
(umask 000; unsquashfs -no-progress -processors 4 -d "$W/image" "$F") >> "$O/extract.log" 2>&1
( cd "$W/image"; find . -print0 | cpio --null -o -H newc -R 0:0 2>>"$O/extract.log" | gzip -1 > "$W/base.gz" )
ls -l "$W/base.gz"; gzip -t "$W/base.gz"

# NoWebDaemon from emu_boot_probe.py on this sample. Each call waits for VM exit.
python "$O/run_vm.py" stock 22
python "$O/run_vm.py" board 65
python "$O/run_vm.py" factory 100
python "$O/run_vm.py" lan 155

python "$O/summarize.py" "$O" stock board factory lan
for item in console.log run.log netstat.txt ss-host.txt probes.txt http.raw http.stderr https.raw https.stderr ip-host.raw ip-host.stderr ip-host.log ip-host-ss.txt qemu.cmd; do
  cp "$O/lan/$item" "$O/$item"
done
