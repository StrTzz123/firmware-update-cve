#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash "$HOME/lab_runs/B07-05/out/commands.sh"'
# Replay of the four final runs. Preserve the original report and raw logs.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B07-05"
umask 077
exec 7>out/.qemu.lock
flock -n 7 || { echo 'B07-05 is busy' >&2; exit 1; }
export RUN_OUT="$PWD/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
source out/support/env.sh
mkdir "$OUT"
echo "Run directory $OUT"
if [[ -e _work || -L _work ]]; then echo 'Existing _work retained; use a clean run directory.' >&2; exit 1; fi
mkdir _work
cleanup() {
    local rc=$?
    trap - EXIT
    set +e
    cd "$BASE" || exit 1
    if pgrep -a qemu-system | grep -F -e 'B07-05-' -e "$BASE/_work/"; then
        echo 'Task VM still present. Retaining work files.' >&2
        exit 1
    fi
    rm -rf -- "$BASE/_work"
    bash "$SUPPORT/finish.sh" || rc=1
    exit "$rc"
}
trap cleanup EXIT
mkdir -p "$WORK"/{tmp,cache,config,home}
date -Is > "$OUT/started.txt"
pgrep -a qemu-system | cut -c1-60 >"$OUT/pgrep-before.txt" || true
bash "$SUPPORT/unpack.sh"
bash "$SUPPORT/probe.sh"
qemu-system-arm -machine help >"$OUT/arm-machines.txt"
bash "$SUPPORT/build.sh" >"$OUT/build.log" 2>&1
for mode in control vendor storage ui-only; do
  bash "$SUPPORT/launch.sh" "$mode" > "$OUT/$mode-run.log" 2>&1
  cat "$OUT/$mode-run.log"
done
python "$SUPPORT/collect.py" | tee "$OUT/verify.log"
cat "$OUT/summary.json"
