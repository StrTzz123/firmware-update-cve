#!/bin/bash
# From client, after the original run:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-27/out/commands.sh'
# Pass --all to include all calibration runs. Replay never overwrites this evidence.
set -eu
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-27"
export B1027_REPLAY="replay-$(date +%Y%m%d%H%M%S)-$$"
. out/env.sh
unset SAVE_LAB_NOR LOAD_LAB_NOR
case ${1:-} in ''|--all) ;; *) echo 'Use commands.sh [--all]' >&2; exit 2;; esac
sha256sum -c out/sample.sha256
sha256sum -c out/tools.sha256
mkdir "$OUT"
echo "New results in $OUT"
# mkdir is also the lock for this sample. Never remove a pre-existing work directory.
mkdir "$W"
trap 'cd "$LAB"; rm -rf -- "$LAB/_work"' EXIT
mkdir -p "$W/tmp" "$W/home" "$W/package"
bash out/unpack.sh
bash out/layout-extra.sh
bash out/probe.sh
# Foreground QEMU via runvm.py. Every call waits for its own PID before returning.
run_vm() {
    python out/runvm.py "$1"
    grep -qx 'QEMU return code 0' "$OUT/$1/state.txt"
}
run_vm nos
run_vm rom
run_vm masked
run_vm io
python out/decode-uart.py
run_vm uart
if [[ ${1:-} == --all ]]; then
    bash out/build.sh 1
    run_vm model1
    bash out/build.sh 2
    run_vm model2
    run_vm modelrom
    bash out/build.sh 3
    run_vm model3
    run_vm modelrom3
    bash out/build.sh 4
    run_vm model4
    run_vm modelrom4
    bash out/build.sh 5
    run_vm modelirq5
    run_vm modelromirq5
    bash out/build.sh 6
    run_vm modelirq6
    run_vm modelirq6long
    bash out/build.sh 7
    run_vm modelirq7
    run_vm modelirq7net
    bash out/build.sh 8
    run_vm modelirq8net
    bash out/build.sh 9
    run_vm modelirq9net
    run_vm modelromirq9
fi
bash out/build.sh 10
SAVE_LAB_NOR=1 run_vm modelromirq10wait
python out/volume.py > "$OUT/volume.txt"
LOAD_LAB_NOR=1 run_vm modelromirq10fatwait
bash out/build.sh 11
LOAD_LAB_NOR=1 run_vm modelirq11netlong
LOAD_LAB_NOR=1 run_vm modelirq11netcheck
python out/report.py
python out/check.py
bash out/finish.sh
trap - EXIT
