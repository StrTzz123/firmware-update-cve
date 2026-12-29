#!/usr/bin/env bash
# Run on Tsinghua using bash ~/lab_runs/B15-09/out/commands.sh
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B15-09"
BASE=$PWD; W="$BASE/_work"; O="$BASE/out"
PY="$HOME/.conda/envs/iotverify/bin/python"
K="$HOME/datasets/kernels/arm_virt"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" PYTHONDONTWRITEBYTECODE=1
export GOCACHE="$W/go-cache" GOTMPDIR="$TMPDIR" GOTELEMETRY=off
umask 077
# A replay uses its own subdirectory under out. Preserve the first run and refuse a concurrent build.
if [[ -e "$W" || -L "$W" ]]; then echo "_work already exists" >&2; exit 1; fi
mkdir "$W"
trap 'rm -rf -- "$W"' EXIT
SRC=$O
if [[ -f "$O/boot.log" ]]; then
    O=$(mktemp -d "$SRC/replay-XXXXXXXX")
    cp "$SRC"/{initramfs.py,run_vm.py,verify_run.py,labinit,labinit.confirm,observe,observe.confirm} "$O/"
fi
echo "Output $O"
export LAB_RUN_WORK="$W"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$W/fw" "$O"
date -Is > "$O/start.txt"
pgrep -a qemu-system | cut -d' ' -f1-2 > "$O/qemu.before" || :
sha256sum sample.fw > "$O/sample.sha256"
grep -q '^5eaa21b3a057852f58dc2eafe35b6b63d53b6e01bfa109dfd298eacf28d27f1e ' "$O/sample.sha256" || exit 1
(cd "$HOME/IotAgentQemu"; "$PY" "$BASE/emu_boot_probe.py" --help) > "$O/probe-help.txt"
gzip -cd sample.fw > "$W/payload"
tar --no-same-owner -xf "$W/payload" -C "$W/fw"
IMG="$W/fw/rootfs_hi3516a_2k_128k_64M.img"
{
  cat "$O/sample.sha256"
  file sample.fw _work/payload
  tar tvf "$W/payload"
  file _work/fw/*; cat _work/fw/*conf
  ubireader_display_info "$IMG"
} > "$O/layout.txt"
ubireader_extract_files -o "$W/unpacked" "$IMG" > "$O/extract.log" 2>&1
R="$W/unpacked/668653237/ubifs"
(
 cd "$R"
 printf '\n=== UBIFS tree (type, bytes, path, symlink target) ===\n'
 LC_ALL=C find . -printf '%y %s %p %l\n' | LC_ALL=C sort
 printf '\n=== Startup and application ELF ===\n'
 ls -l init sbin/init bin/sh lib/ld-linux.so.3
 for f in bin/busybox usr/sbin/{aistreamer,SysMnd,wan_daemon,vsftpd,DateTimeDaemon}; do
    file "$f"; readelf -h "$f"; readelf -A "$f"
 done
) >> "$O/layout.txt"
rc=0
(
 cd ~/IotAgentQemu
 ~/.conda/envs/iotverify/bin/python ~/lab_runs/B15-09/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1
) || rc=$?
echo "$rc" > "$O/boot.exit"
# The three early returns only print JSON to stdout. Keep that exact JSON too.
if [[ ! -s "$O/boot.json" ]] && "$PY" -m json.tool "$O/boot.log" > /dev/null; then
  cp "$O/boot.log" "$O/boot.json"
fi

# NoWebDaemon in this sample. Build and run the two guest images sequentially.
"$PY" "$O/initramfs.py" "$IMG" "$R" "$K" "$W/base.cpio.gz" base | tee "$O/base-build.log"
"$PY" "$O/run_vm.py" base | tee "$O/base-run.log"
"$PY" "$O/initramfs.py" "$IMG" "$R" "$K" "$W/confirm.cpio.gz" confirm | tee "$O/confirm-build.log"
"$PY" "$O/run_vm.py" confirm | tee "$O/confirm-run.log"
{
  date -Is
  qemu-system-arm --version
  "$PY" --version
  "$PY" -c "from importlib.metadata import version; print('ubi-reader', version('ubi-reader'))"
  curl -V
  sha256sum emu_boot_probe.py "$K"/vmlinuz-6.1.0-50-armmp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio_console}.ko
  sha256sum "$R"/bin/busybox "$R"/usr/sbin/aistreamer "$R"/WebUI/index.html
  sha256sum "$W"/{base,confirm}.cpio.gz
} > "$O/environment.txt"
qemu-system-arm -machine help > "$O/arm-machines.txt"

(
 cd "$R"
 for f in etc/inittab etc/init.d/{rcS,S02ubifs,S03eeprom,service,streaming} etc/default/default.conf; do
   printf '\n--- /%s ---\n' "$f"
   case "$f" in
      etc/inittab) grep -nE '^::(sysinit|once|respawn)' "$f";;
      etc/init.d/rcS) grep -nE 'mount -a|initscript' "$f";;
      etc/init.d/S02ubifs) grep -nE '^(UBIFS_(BACKUP|CONFIG)|CONFIG_MTD_NUM|BACKUP_MTD_NUM)=' "$f";;
      etc/init.d/S03eeprom) grep -nE '^DEFAULT_MODEL|invalid serial|cp -f .*devcap' "$f";;
      etc/init.d/service) grep -nE 'network start|ftpd start|SysMnd &|streaming start' "$f";;
      etc/init.d/streaming) grep -nE '^[[:space:]]*(ivs &|aistreamer &|dropbear$|/etc/aistreamer_monitor.sh &)' "$f";;
      etc/default/default.conf) grep -nE '^(NET_IP|NET_TYPE|PORT_(HTTP|HTTPS|CONTROL|STREAM|RTSP|SEARCH1))=' "$f";;
   esac
 done
) > "$O/boot-chain.txt"
"$PY" "$O/verify_run.py" "$R" | tee "$O/verification.txt"
sha256sum -c "$O/sample.sha256" > "$O/checksum-after.txt"
pgrep -a qemu-system | cut -d' ' -f1-2 > "$O/qemu.after" || :
"$PY" - "$O" <<'CHECK_PROCESSES' > "$O/cleanup.txt"
import json, pathlib, sys
o = pathlib.Path(sys.argv[1])
for name in ("base","confirm"):
    run = json.loads((o/name/"run.json").read_text())
    pid = run["pid"]
    stopped = not pathlib.Path(f"/proc/{pid}").exists()
    print(name,"pid",pid,"wait result",run["qemu_rc"],"pid absent",stopped)
    assert stopped
CHECK_PROCESSES
rm -rf -- "$W"
test ! -e "$W"
echo "_work removed" >> "$O/cleanup.txt"
date -Is >> "$O/cleanup.txt"
cat "$O/checksum-after.txt" "$O/cleanup.txt"
trap - EXIT

