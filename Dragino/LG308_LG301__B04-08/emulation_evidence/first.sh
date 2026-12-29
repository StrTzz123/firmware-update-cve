#!/usr/bin/env bash
set -eu
source "$HOME/lab_runs/B04-08/out/env.sh"
install -m755 "$BASE/out/qemu-probe.sh" "$WORK/qemu-system-mips"
cd "$HOME/IotAgentQemu"
code=0
"$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --rootfs "$WORK/rootfs" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1 || code=$?
printf '%s\n' "$code" > "$OUT/boot.rc"
