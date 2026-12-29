#!/bin/bash
set -eu
. "$HOME/lab_runs/B10-27/out/env.sh"
cd "$HOME/IotAgentQemu"
py="$HOME/.conda/envs/iotverify/bin/python"
"$py" "$LAB/emu_boot_probe.py" --help > "$OUT/probe-help.txt" 2>&1
run_probe() {
  local root="$1" name="$2" rc=0
  "$py" "$LAB/emu_boot_probe.py" --rootfs "$root" --probe "GET /" --json "$OUT/$name.json" > "$OUT/$name.log" 2>&1 || rc=$?
  echo "$rc" > "$OUT/$name.exit"
  if [[ ! -e "$OUT/$name.json" ]]; then
    "$py" -c 'import json,sys; json.load(open(sys.argv[1]))' "$OUT/$name.log" && cp "$OUT/$name.log" "$OUT/$name.json"
  fi
}
# No Linux rootfs in archive. Try the actual image directory, then a documented layout for ELF identification only.
run_probe "$W/images" boot
mkdir -p "$W/profile/bin"
ln "$W/images/NOS.bin" "$W/profile/bin/NOS"
run_probe "$W/profile" profile
