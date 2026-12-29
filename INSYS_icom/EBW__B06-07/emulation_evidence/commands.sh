#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-07/out/commands.sh'
# REBUILD=1 rebuilds Linux. EXTRA_TRIALS=1 replays the negative controls.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B06-07"
export BASE=$PWD OUT=$PWD/out WORK=$PWD/_work PYTHONDONTWRITEBYTECODE=1
export TMPDIR=$WORK/tmp XDG_CACHE_HOME=$WORK/cache XDG_CONFIG_HOME=$WORK/config BINWALK_USER_DIR=$WORK/binwalk
umask 077

SRC="$BASE/out"
sha256sum -c "$SRC/sample.sha256"
mkdir "$WORK" || { echo 'Existing _work, refusing to overwrite' >&2; exit 1; }
export OUT="$SRC/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$OUT"
echo "$OUT"
finish() {
  if pgrep -a qemu-system | grep -F "$WORK/" > "$OUT/leftover.txt"; then
    echo 'QEMU still using the work directory. See leftover.txt.' >&2
    return 1
  fi
  rm -rf -- "$WORK"
  sha256sum -c "$SRC/sample.sha256" >> "$OUT/cleanup.log"
}
trap finish EXIT
unset MODEL DUAL_NIC LABEL
cp "$SRC"/{lab-init,pack.sh,observe.sh,vm.py,prepare-test.sh,final-runs.sh,arm-min.config,build-inputs.sha256,linux_subset.py} "$OUT/"
source "$SRC/extract.sh"
source "$SRC/probe.sh"
if [[ "${REBUILD:-0}" = 1 ]]; then
  bash "$SRC/fetch.sh" >"$OUT/fetch.log" 2>&1
  bash "$SRC/unpack.sh" >"$OUT/linux-unpack.log" 2>&1
  bash "$SRC/build.sh" >"$OUT/build.log" 2>&1
else
  (cd "$SRC" && sha256sum -c kernel.sha256)
  cp "$SRC/zImage-6.1.100-oabi" "$OUT/"
fi
if [[ "${EXTRA_TRIALS:-0}" = 1 ]]; then
  bash "$SRC/attempt.sh"
  bash "$OUT/pack.sh"
  python "$OUT/vm.py" factory
fi
bash "$OUT/final-runs.sh" > "$OUT/final-runs.log" 2>&1
python "$SRC/verify.py" | tee "$OUT/check.txt"

