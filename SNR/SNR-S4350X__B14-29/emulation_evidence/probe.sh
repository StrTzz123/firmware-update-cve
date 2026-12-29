#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/IotAgentQemu"
"$PY" "$RUN/emu_boot_probe.py" --help >"$O/probe-help.txt"
rc=0
"$PY" "$RUN/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1 || rc=$?
echo "$rc" >"$O/boot.exit"
if [[ ! -s "$O/boot.json" ]] && "$PY" -m json.tool "$O/boot.log" >/dev/null 2>&1; then
  cp "$O/boot.log" "$O/boot.json"
fi
cat "$O/boot.log"
