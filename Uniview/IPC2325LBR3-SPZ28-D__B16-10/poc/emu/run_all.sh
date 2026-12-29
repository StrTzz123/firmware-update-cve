#!/usr/bin/env bash
# Full B16-10 PoC on the server: build the forged package + initramfs images, then
#   boot #1  vendor userland, updater tests [A]..[G] (inside a loopback-only netns, with
#            a stand-in cloud on 127.0.0.1:80)                 -> _work/run_updater/
#   boot #2  the rootfs re-extracted from the accepted (tampered) program.bin -> _work/run_boot/
# usage: bash run_all.sh            (one VM at a time; ~2.5 minutes)
set -eu
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
R=$(cd "$(dirname "$0")/../.." && pwd); W=$R/_work
PY=$HOME/.conda/envs/iotverify/bin/python
bash "$R/poc/emu/build_poc.sh" "$W"
rm -rf "$W/run_updater" "$W/run_boot"; mkdir -p "$W/run_updater" "$W/run_boot"
unshare -Urn sh "$R/poc/emu/netns_run.sh" "$R" "$W/virt_poc.cpio.gz" "$W/cloud" "$W/run_updater" 400 >"$W/run_updater/run_vm.log" 2>&1
"$PY" -I "$R/poc/emu/run_vm.py" "$W/virt_boot.cpio.gz" "$W/run_boot" 240 >"$W/run_boot/run_vm.log" 2>&1
command grep -E "'result'" "$W/run_updater/run_vm.log" "$W/run_boot/run_vm.log"
