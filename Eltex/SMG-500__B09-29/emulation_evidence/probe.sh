#!/bin/bash
cd ~/IotAgentQemu || exit 1
~/.conda/envs/iotverify/bin/python ~/lab_runs/B09-29/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1
rc=$?
echo "$rc" > "$O/boot.exit"
# The helper prints JSON to stdout only for its early exits.
if [ ! -s "$O/boot.json" ] && python -m json.tool "$O/boot.log" >/dev/null 2>&1; then
  cp "$O/boot.log" "$O/boot.json"
  echo 'Copied from stdout (early exit)' >"$O/boot.json.source"
fi
exit 0
