#!/usr/bin/env bash
set -eu
cd "$HOME/IotAgentQemu"
rc=0
"$HOME/.conda/envs/iotverify/bin/python" "$HOME/lab_runs/B02-15/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
echo "$rc" > "$O/boot.exit"
if [[ ! -s "$O/boot.json" ]]; then
  "$PY" -m json.tool "$O/boot.log" > "$W/probe-stdout.json" 2>"$W/json.err" && cp "$O/boot.log" "$O/boot.json" && echo 'boot.json copied verbatim from stdout (tool exited before --json)' > "$O/boot.origin" || cat "$W/json.err" > "$O/boot.origin"
else
  echo 'boot.json produced directly by --json' > "$O/boot.origin"
fi
