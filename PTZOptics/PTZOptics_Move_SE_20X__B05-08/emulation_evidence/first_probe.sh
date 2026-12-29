cd "$HOME/IotAgentQemu" || exit 1
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B05-08/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
echo "$rc" > "$O/boot.exit"
if [ ! -e "$O/boot.json" ] && python -m json.tool "$O/boot.log" >/dev/null; then cp "$O/boot.log" "$O/boot.json"; fi
