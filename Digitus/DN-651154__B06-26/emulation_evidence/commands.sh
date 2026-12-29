#!/bin/bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-26/out/commands.sh'
# Use 'all' for the full sequence, including unsuccessful trials.
# Each replay writes under a fresh out/replay-* directory.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B06-26" || exit 1
export base=$PWD w=$PWD/_work
mode=web; if [ "$#" -gt 0 ]; then mode=$1; fi
case "$mode" in web|all) ;; *) echo 'Usage: commands.sh [web|all]' >&2; exit 2 ;; esac
sha256sum -c out/sample.sha256
test -d out && test ! -L out
mkdir -m 700 "$w" || exit 1
out=$(mktemp -d "$base/out/replay-XXXXXXXX")
export out
echo "Output $out"
trap 'bash "$base/out/cleanup.sh"' EXIT
mkdir -m 700 "$w/tmp" "$w/home"
export TMPDIR=$w/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$w/home/.cache PYTHONNOUSERSITE=1
sha256sum sample.fw > "$out/sample.sha256"
bash out/unpack.sh
bash out/initramfs.sh
bash out/layout.sh
# Original invocation with out=$HOME/lab_runs/B06-26/out, w=$HOME/lab_runs/B06-26/_work
# cd ~/IotAgentQemu
# ~/.conda/envs/iotverify/bin/python ~/lab_runs/B06-26/emu_boot_probe.py --rootfs "$w/rootfs" --probe "GET /" --json "$out/boot.json" > "$out/boot.log" 2>&1
bash out/first.sh
cat "$out/boot.log"
if [ "$mode" = all ]; then
  bash out/full.sh vendor
  bash out/full.sh direct
fi
bash out/lab-tls.sh
if [ "$mode" = all ]; then
  bash out/full.sh labtls
  bash out/nvram-build.sh
  bash out/full.sh ram
  bash out/api-build.sh
  bash out/full.sh ramapi
fi
bash out/board-build.sh
if [ "$mode" = all ]; then bash out/full.sh board; fi
bash out/full.sh boardweb
python out/collect.py
