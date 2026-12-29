#!/bin/bash
set -eu
base=$HOME/lab_runs/B13-08
r=${REPORT:-$base/out}
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B13-08/emu_boot_probe.py --rootfs "$base/_work/rootfs" --probe "GET /" --json "$r/boot.json" > "$r/boot.log" 2>&1 || rc=$?
echo "$rc" >"$r/boot.exit"
if [ ! -e "$r/boot.json" ] && python -m json.tool "$r/boot.log" >/dev/null 2>&1; then
    cp "$r/boot.log" "$r/boot.json"
fi
cat "$r/boot.log"
