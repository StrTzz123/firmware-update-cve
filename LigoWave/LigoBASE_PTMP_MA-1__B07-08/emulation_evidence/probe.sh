set -eu
source "$HOME/lab_runs/B07-08/out/env.sh"
cd "$HOME/IotAgentQemu"
rc=0
isolate_lab "$HOME/.conda/envs/iotverify/bin/python" "$LAB/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1 || rc=$?
echo "$rc" >"$O/boot.exit"
cat "$O/boot.log"
