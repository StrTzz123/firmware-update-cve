#!/bin/bash
source "$HOME/lab_runs/B08-10/out/env.sh"
cd "$HOME/IotAgentQemu" || exit 1
"$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1
rc=$?
echo "$rc" >"$OUT/boot.exit"
# The tool prints its early exit JSON only to stdout.
if [ ! -s "$OUT/boot.json" ] && python -m json.tool "$OUT/boot.log" >/dev/null 2>&1; then
  cp "$OUT/boot.log" "$OUT/boot.json"
fi
cat "$OUT/boot.log"
