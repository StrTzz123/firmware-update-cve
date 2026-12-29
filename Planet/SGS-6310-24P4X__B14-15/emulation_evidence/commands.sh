#!/usr/bin/env bash
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-15/out/commands.sh'
# The default repeats the final run. "all" also repeats the earlier working invocations.
# "check" verifies extraction, probe tool and plugin build without starting a manual VM.
set -euo pipefail
umask 077
ulimit -c 0
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
cd "$HOME/lab_runs/B14-15"
ROOT=$PWD
PY=$HOME/.conda/envs/iotverify/bin/python
MODE=${1:-confirm}
case "$MODE" in confirm|check|all) ;; *) echo 'Usage: bash out/commands.sh [confirm|all|check]' >&2; exit 2;; esac
exec 9<"$ROOT/out/commands.sh"
flock -n 9 || { echo 'Replay already running' >&2; exit 1; }
sha256sum -c out/sample.sha256
# Keep the original out/ evidence unchanged, even if invoked again.
RUN=$(mktemp -d "$ROOT/out/replay.XXXXXXXX")
cd "$RUN"
printf 'Replay results: %s/out\n' "$RUN"
mkdir -m 700 out _work _work/tmp _work/cache _work/unzip
export TMPDIR=$RUN/_work/tmp XDG_CACHE_HOME=$RUN/_work/cache GOCACHE=$RUN/_work/cache/go
clean_run() {
    cd "$RUN"
    rm -rf -- "$RUN/_work"
    (pgrep -a qemu-system || :) | awk '{print $1,$2}' >out/qemu.cleanup.txt
    (cd "$ROOT"; sha256sum -c out/sample.sha256) >out/sample.verify.txt
}
trap clean_run EXIT
ln -s "$ROOT/sample.fw" sample.fw
cp "$ROOT"/out/{unpack.py,layout.sh,run_vm.py,board.c,collect.py} out/
(pgrep -a qemu-system || :) | awk '{print $1,$2}' >out/qemu.before.txt
LC_ALL=C.UTF-8 7z l sample.fw >out/archive.txt
LC_ALL=C.UTF-8 7z x -o_work/unzip sample.fw >>out/archive.txt
binwalk _work/unzip/*.bin >out/binwalk.txt 2>&1
"$PY" out/unpack.py >out/parts.txt
binwalk _work/tail.bin >out/tail.binwalk.txt 2>&1
binwalk _work/payload/firmware.bin >out/payload.binwalk.txt 2>&1
bash out/layout.sh >out/layout.txt 2>&1
# The original run used RUN=$HOME/lab_runs/B14-15. The payload directory is the
# only extracted executable image. There is no Linux rootfs in this package.
rc=0
( cd "$HOME/IotAgentQemu" && "$PY" "$ROOT/emu_boot_probe.py" \
    --rootfs "$RUN/_work/payload" --probe "GET /" --json "$RUN/out/boot.json" \
    >"$RUN/out/boot.log" 2>&1 ) || rc=$?
printf '%d\n' "$rc" >out/boot.exit
if [[ ! -s out/boot.json ]]; then
    "$PY" -m json.tool out/boot.log >/dev/null
    cp out/boot.log out/boot.json
fi
cat out/boot.log
# This board adapter uses internal interfaces for this specific installed QEMU build.
qemu-system-mips --version | grep -F '10.2.1'
gcc -Wall -O2 -fPIC -shared -o _work/board.so out/board.c
if [[ $MODE == check ]]; then exit 0; fi
if [[ $MODE == all ]]; then
    "$PY" out/run_vm.py malta24
    "$PY" out/run_vm.py masked --mask-pic --seconds 7
    "$PY" out/run_vm.py picio --pic-io --seconds 8
    # The initial plugin syntax error in out/tick/stderr.log has been corrected.
    "$PY" out/run_vm.py timer --pic-io --board --seconds 10
    "$PY" out/run_vm.py spi --pic-io --board --spi --seconds 15
    "$PY" out/run_vm.py nor34 --cpu 34Kf --pic-io --board --nor --seconds 25
fi
"$PY" out/run_vm.py confirm --cpu 34Kf --pic-io --board --nor --early --seconds 35
"$PY" out/collect.py
cat out/runs.tsv out/manual.json
