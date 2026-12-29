#!/bin/bash
# Run on Tsinghua with:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-10/out/commands.sh'
# Runs use separate result directories and a single exclusive workspace.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-10" || exit 1
sha256sum -c out/sample.before.sha256
export B08_REPLAY=run-$(date +%Y%m%d%H%M%S)-$$
mkdir "out/$B08_REPLAY"
mkdir _work
source out/env.sh
trap 'bash "$BASE/out/cleanup.sh" > "$OUT/cleanup.log" 2>&1 || { cat "$OUT/cleanup.log"; exit 1; }' EXIT
printf 'Results in %s\n' "$OUT"
cp out/{module.S,start,observe,mkinit.py,run.py,verify.py,*.sh} "$OUT/"
pgrep -a qemu-system | awk 'NF {print $1,$2}' >"$OUT/qemu.before.txt" || :
sha256sum sample.fw > "$OUT/sample.before.sha256"
(cd "$HOME/IotAgentQemu" && "$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --help) > "$OUT/help.txt" 2>&1
bash out/unpack.sh
# probe.sh stores the tool exit code separately; always read outcome from boot.json.
bash out/probe.sh
if pgrep -a qemu-system | grep -F "$BASE/"; then
    echo 'Harness has not shut down; refusing to start another guest.' >&2
    exit 1
fi
bash out/inspect.sh
bash out/build.sh
python -u "$OUT/run.py"
python "$OUT/verify.py"
