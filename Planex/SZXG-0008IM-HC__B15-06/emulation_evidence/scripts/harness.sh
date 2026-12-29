#!/usr/bin/env bash
set -u
cd "$HOME/IotAgentQemu" || exit 1
export GOPATH="$W/go" GOCACHE="$W/cache/go" XDG_CONFIG_HOME="$W/config" GOTELEMETRY=off GOFLAGS="-mod=readonly"
date -Is > "$OUT/harness-status.txt"
"$HOME/.conda/envs/iotverify/bin/python" "$HOME/lab_runs/B15-06/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1
rc=$?
echo "exit=$rc" >> "$OUT/harness-status.txt"
date -Is >> "$OUT/harness-status.txt"
cat "$OUT/boot.log"
exit "$rc"
