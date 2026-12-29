#!/usr/bin/env bash
. "$HOME/lab_runs/B16-11/out/env.sh"
cd "$HOME/IotAgentQemu"
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B16-11/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
echo "$rc" > "$O/boot.exit"
# Early returns print a JSON object but never open --json. Keep stdout unchanged.
if [ ! -e "$O/boot.json" ] && "$PY" -m json.tool "$O/boot.log" >/dev/null 2>&1; then
  cp "$O/boot.log" "$O/boot.json"
  echo 'JSON copied byte-for-byte from stdout on early return.' > "$O/boot.source"
fi
