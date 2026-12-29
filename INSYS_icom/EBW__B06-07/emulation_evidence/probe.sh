#!/usr/bin/env bash
set -euo pipefail
(
 cd "$HOME/IotAgentQemu"
 rc=0
 "$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --rootfs "$WORK/ebw" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1 || rc=$?
 echo "$rc" > "$OUT/boot.rc"
 if [ ! -s "$OUT/boot.json" ] && python -m json.tool "$OUT/boot.log" >/dev/null 2>&1; then cp "$OUT/boot.log" "$OUT/boot.json"; fi
)
