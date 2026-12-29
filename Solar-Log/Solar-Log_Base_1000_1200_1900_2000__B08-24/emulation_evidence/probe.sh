#!/usr/bin/env bash
set -eu
source "$HOME/lab_runs/B08-24/out/env.sh"
cd "$HOME/IotAgentQemu"
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-24/emu_boot_probe.py --rootfs "$BASE/_work/root" --probe "GET /" --json ~/lab_runs/B08-24/out/boot.json > ~/lab_runs/B08-24/out/boot.log 2>&1 || rc=$?
echo "$rc" > "$BASE/out/boot.exit"
if [ ! -s "$BASE/out/boot.json" ]; then
 python - <<'PY'
import json,os,pathlib
p=pathlib.Path(os.environ['BASE'],'out')
try: result=json.loads((p/'boot.log').read_text())
except ValueError: result={"source":"probe.sh", "exit":int((p/'boot.exit').read_text()),"error_log":"boot.log"}
(p/'boot.json').write_text(json.dumps(result,indent=2)+'\n')
PY
fi
