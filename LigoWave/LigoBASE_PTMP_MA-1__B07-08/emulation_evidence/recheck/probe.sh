set -eu
source "$HOME/lab_runs/B07-08/out/recheck/env.sh"
cd "$HOME/IotAgentQemu"
rc=0
isolate_lab "$HOME/.conda/envs/iotverify/bin/python" "$LAB/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$P/boot.json" >"$P/boot.log" 2>&1 || rc=$?
echo "$rc" >"$P/boot.exit"
cat "$P/boot.log"
