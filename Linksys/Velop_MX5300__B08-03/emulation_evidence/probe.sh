#!/usr/bin/env bash
set -eu
export IOT_QEMU_ARM="$BASE/_work/qemu-system-arm"
install -m 700 "$BASE/out/harness-qemu.sh" "$IOT_QEMU_ARM"
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-03/emu_boot_probe.py --help >"$OUT/help.txt" 2>&1
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-03/emu_boot_probe.py --rootfs "$ROOT" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1 || rc=$?
echo "$rc" > "$OUT/boot.rc"
if [ ! -s "$OUT/boot.json" ]; then
  python - <<'PY'
import json,os,pathlib
d=pathlib.Path(os.environ['OUT'])
try: data=json.loads((d/'boot.log').read_text())
except ValueError: print('Non-JSON output, see boot.log')
else: (d/'boot.json').write_text(json.dumps(data,indent=2)+'\n')
PY
fi
cat "$OUT/boot.log"
