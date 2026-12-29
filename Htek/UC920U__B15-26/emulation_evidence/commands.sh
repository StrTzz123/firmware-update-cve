#!/usr/bin/env bash
# Run on Tsinghua. Replays the boot from the original sample without overwriting logs.
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-26/out/commands.sh'
set -eu
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PY="$HOME/.conda/envs/iotverify/bin/python" PYTHONDONTWRITEBYTECODE=1
cd "$HOME/lab_runs/B15-26"
base=$PWD
exec 9<out/commands.sh
flock -n 9 || { echo 'Another replay is in progress'; exit 1; }
sha256sum -c out/sample.sha256
mkdir _work
dest=$(mktemp -d "$base/out/replay-XXXXXXXX")
echo "Logs: $dest"
export B="$base/_work/replay"
mkdir -p "$B/_work"
export TMPDIR="$B/_work" XDG_CACHE_HOME="$B/_work/cache"
ln -s "$dest" "$B/out"
ln -s "$base/sample.fw" "$B/sample.fw"
ln -s "$base/emu_boot_probe.py" "$B/emu_boot_probe.py"
cp out/*.py out/*.sh "$dest/"
cd "$B"
cleanup_run() {
  cd "$base"
  pgrep -a qemu-system | awk '{print $1,$2}' >"$dest/qemu_after.txt" || :
  sha256sum -c out/sample.sha256 >"$dest/sample_check.txt"
  rm -rf -- "$base/_work"
}
trap cleanup_run EXIT
pgrep -a qemu-system | awk '{print $1,$2}' >out/qemu_before.txt || :
sha256sum sample.fw >out/sample.sha256
bash out/versions.sh
bash out/unpack.sh
bash out/extract.sh
bash out/layout.sh
bash out/diagnostics.sh
qemu-system-arm -machine help >out/machines.txt
bash out/probe.sh
cat out/boot.log
"$PY" out/resources.py
# Each run builds one initramfs, starts one child, samples sockets, curls
# the localhost forward, then terminates and waits for that child.
bash out/round.sh baseline serial tmpfs nocss framebuffer simplefb romres compat compat-wire compat-http
"$PY" out/report.py
"$PY" out/check.py >out/cleanup.txt
for f in console.log dmesg.log netstat.txt ss_host.txt; do ln -s "romres/$f" "out/$f"; done
