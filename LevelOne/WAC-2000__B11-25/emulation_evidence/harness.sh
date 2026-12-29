#!/usr/bin/env bash
set -u
export IOT_QEMU_MIPSEL="$O/harness-qemu" GOPATH="$W/go" GOMODCACHE="$W/go/pkg/mod" GOFLAGS='-buildvcs=false -mod=readonly' GOMAXPROCS=8 GOPROXY=off
cd ~/IotAgentQemu || exit 1
date -u > "$O/boot.status"
~/.conda/envs/iotverify/bin/python ~/lab_runs/B11-25/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1
rc=$?
echo "exit=$rc" >> "$O/boot.status"; date -u >> "$O/boot.status"
cat "$O/boot.log"
exit "$rc"
