#!/usr/bin/env bash
cd "$HOME/IotAgentQemu" || exit 2
"$PY" "$BASE/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1
rc=$?
printf '%s\n' "$rc" > "$OUT/boot.exit"
exit "$rc"
