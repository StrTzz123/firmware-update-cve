#!/usr/bin/env bash
set -eu
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B06-04/emu_boot_probe.py --rootfs "$RUN/_work/squashfs" --probe "GET /" --json "$RUN/out/boot.json" > "$RUN/out/boot.log" 2>&1 || rc=$?
printf 'exit=%s\n' "$rc" > "$RUN/out/boot.status"
if [[ ! -s "$RUN/out/boot.json" ]] && python -m json.tool "$RUN/out/boot.log" >/dev/null 2>&1; then
  cp "$RUN/out/boot.log" "$RUN/out/boot.json"
  echo 'boot.json copied verbatim from boot.log (helper returned before --json)' >> "$RUN/out/boot.status"
fi
