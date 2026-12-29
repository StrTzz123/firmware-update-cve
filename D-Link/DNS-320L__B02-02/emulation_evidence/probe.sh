#!/usr/bin/env bash
set -eu
B=$HOME/lab_runs/B02-02
export IOT_QEMU_ARM=$B/out/arm-isolated
export GOCACHE=$B/_work/cache/go GOPATH=$B/_work/go GOTELEMETRY=off GOFLAGS=-buildvcs=false GOMAXPROCS=4
cd "$HOME/IotAgentQemu"
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B02-02/emu_boot_probe.py --rootfs "$B/_work/rootfs" --probe "GET /" --json ~/lab_runs/B02-02/out/boot.json > ~/lab_runs/B02-02/out/boot.log 2>&1 || rc=$?
echo "$rc" >"$B/out/boot.exit"
# The helper returns before writing --json on some errors.
if [ ! -s "$B/out/boot.json" ] && python -m json.tool "$B/out/boot.log" >/dev/null 2>&1; then
 cp "$B/out/boot.log" "$B/out/boot.json"
fi
