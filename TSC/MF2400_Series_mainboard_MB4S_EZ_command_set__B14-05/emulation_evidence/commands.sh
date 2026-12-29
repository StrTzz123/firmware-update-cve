#!/usr/bin/env bash
# Run on the server. From the client use
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-05/out/commands.sh'
# A normal run repeats extraction, the supplied helper and the successful QEMU configuration.
# Set B14_STAGES=all on the server to also replay prior bring-up diagnostics sequentially.
set -euo pipefail
umask 077
ulimit -c 0
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B14-05"
BASE=$PWD
PY="$HOME/.conda/envs/iotverify/bin/python"
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$BASE/_work/tmp" XDG_CACHE_HOME="$BASE/_work/cache" XDG_CONFIG_HOME="$BASE/_work/config" GOCACHE="$BASE/_work/gocache"
test -f out/sample.sha256
sha256sum -c out/sample.sha256
export B14_OUT="out/replay_$(date -u +%Y%m%dT%H%M%SZ)_$$"
D=$B14_OUT
mkdir "$D"
echo "Results in $BASE/$D"
record_processes() {
    # Keep only PID and executable for unrelated shared-server jobs.
    { pgrep -a qemu-system || true; } | awk '{print $1,$2}'
}
record_processes >"$D/before.txt"
mkdir _work
finish() {
    rc=$?
    trap - EXIT
    cd "$BASE"
    rm -rf -- "$BASE/_work"
    {
        date -u
        sha256sum -c out/sample.sha256
        test ! -e _work && echo '_work removed'
        echo 'pgrep -a qemu-system (PID and executable)'
        record_processes
    } >"$D/cleanup.log"
    cat "$D/cleanup.log"
    exit "$rc"
}
trap finish EXIT
mkdir "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" _work/unpacked
{
    date -u
    hostname
    qemu-system-arm --version
    "$PY" --version
    "$PY" -c 'import capstone; print("capstone",capstone.__version__)'
    curl -q --version
    command -v binwalk
    sha256sum emu_boot_probe.py out/{commands.sh,unpack.py,inspect_image.py,run_vm.py,timer.py,ethernet.py,verify.py}
} > "$D/tools.txt"
FW=_work/unpacked/MB4S_VA2.12A.1_EZD.NEW
BIN=_work/unpacked/MB4S.bin
{
    file sample.fw
    sha256sum sample.fw
    unzip -l sample.fw
    unzip -q sample.fw -d _work/unpacked
    ls -l _work/unpacked
    file _work/unpacked/*
    sha256sum _work/unpacked/*
    readelf -h "$FW" 2>&1 || true
    od -Ax -tx1z -N 384 "$FW"
    tail -c 192 "$FW" | od -Ax -tx1z
    "$PY" out/unpack.py | tee "$D/decode.txt"
    ls -l _work/unpacked
    file "$BIN"
    readelf -h "$BIN" 2>&1 || true
    "$PY" out/inspect_image.py
} >"$D/layout.txt" 2>&1
HOME="$BASE/_work" binwalk "$FW" >"$D/binwalk.txt" 2>&1
HOME="$BASE/_work" binwalk "$BIN" >"$D/decoded-binwalk.txt" 2>&1
qemu-system-arm -machine help >"$D/machines.txt"
# No Linux rootfs exists. Report how the supplied profiler classifies the extracted directory.
rc=0
( cd "$HOME/IotAgentQemu" && "$PY" "$BASE/emu_boot_probe.py" --rootfs "$BASE/_work/unpacked" --probe "GET /" --json "$BASE/$D/boot.json" ) >"$D/boot.log" 2>&1 || rc=$?
echo "$rc" >"$D/boot.exit"
if [[ ! -s $D/boot.json ]]; then
    "$PY" -m json.tool "$D/boot.log" >/dev/null
    cp "$D/boot.log" "$D/boot.json"
fi
cat "$D/boot.log"
run_stage() {
    local label=$1
    mkdir "$D/$label"
    "$PY" out/run_vm.py "$label" >"$D/$label/run.log" 2>&1 || { tail -n 30 "$D/$label/run.log"; return 1; }
    cat "$D/$label/status.txt"
}
if [[ ${B14_STAGES:-} == all ]]; then
    for label in arm926 flat uart adc nand clock pit ticks pitirq ohci mdio emac extended phy queue; do
        run_stage "$label"
    done
fi
run_stage lan
cp "$D/lan/console.log" "$D/console.log"
cp "$D/lan/qemu.log" "$D/qemu.log"
cp "$D/lan/ss.txt" "$D/netstat.txt"
cp "$D/lan/curl1.out" "$D/probes.txt"
cp "$D/lan/curl1.err" "$D/curl.log"
"$PY" out/verify.py "$D"
