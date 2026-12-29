cd ~/IotAgentQemu || exit 2
~/.conda/envs/iotverify/bin/python ~/lab_runs/B09-22/emu_boot_probe.py --rootfs "$BASE/_work/rootfs" --probe "GET /" --json "$BASE/out/boot.json" > "$BASE/out/boot.log" 2>&1
rc=$?
echo "$rc" >"$BASE/out/boot.exit"
if [ ! -s "$BASE/out/boot.json" ]; then
  "$PY" -m json.tool "$BASE/out/boot.log" >/dev/null && cp "$BASE/out/boot.log" "$BASE/out/boot.json"
fi
exit "$rc"
