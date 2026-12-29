#!/usr/bin/env bash
set -eu
cd "$HOME/IotAgentQemu"
py="$HOME/.conda/envs/iotverify/bin/python"
"$py" "$BASE/emu_boot_probe.py" --help >"$OUT/boot-help.txt" 2>&1
rc=0
"$py" "$BASE/emu_boot_probe.py" --rootfs "$WORK/rootfs" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1 || rc=$?
printf '%s\n' "$rc" > "$OUT/boot.exit"
# Early exits (including NoWebDaemon) skip the tool's --json write.
if [ "$rc" != 0 ] && "$py" -m json.tool "$OUT/boot.log" >/dev/null 2>&1; then
  cp "$OUT/boot.log" "$OUT/boot.json"
  echo "Exit $rc; boot.json copied from JSON on stdout." >"$OUT/boot-source.txt"
fi
cat "$OUT/boot.log"
