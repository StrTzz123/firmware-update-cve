#!/bin/bash
export GOCACHE="$LAB/_work/cache/go" GOTMPDIR="$TMPDIR" GOTELEMETRY=off
cd ~/IotAgentQemu || exit 1
~/.conda/envs/iotverify/bin/python ~/lab_runs/B05-21/emu_boot_probe.py --rootfs "$LAB/_work/rootfs" --probe "GET /" --json ~/lab_runs/B05-21/out/boot.json > ~/lab_runs/B05-21/out/boot.log 2>&1
rc=$?
echo "$rc" > "$LAB/out/boot.exit"
if [ ! -s "$LAB/out/boot.json" ] && python -m json.tool "$LAB/out/boot.log" >/dev/null 2>&1; then
    cp "$LAB/out/boot.log" "$LAB/out/boot.json"
fi
cat "$LAB/out/boot.log"
