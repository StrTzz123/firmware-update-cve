#!/usr/bin/env bash
# On Tsinghua: ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B06-04 && bash out/commands.sh'
# Replay only this sample. Each replay gets a new output directory.
# Original first pass used RUN=$HOME/lab_runs/B06-04, TMPDIR=$RUN/_work.
# cd ~/IotAgentQemu
# ~/.conda/envs/iotverify/bin/python ~/lab_runs/B06-04/emu_boot_probe.py --rootfs ~/lab_runs/B06-04/_work/squashfs --probe "GET /" --json ~/lab_runs/B06-04/out/boot.json > ~/lab_runs/B06-04/out/boot.log 2>&1
# See inventory.sh for unsquashfs, file and readelf; runvm.py for QEMU/ss/curl.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
cd ~/lab_runs/B06-04
BASE=$PWD
sha256sum -c out/sample.sha256
# No reuse or deletion of any existing workspace.
mkdir -m700 "$BASE/_work"
export RUN="$BASE/_work/replay"
export TMPDIR="$RUN/_work" XDG_CACHE_HOME="$RUN/_work/cache"
D="$BASE/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir -p "$TMPDIR"
mkdir "$D"
finish() {
    rc=$?
    trap - EXIT
    set +e
    cd "$BASE" || exit 1
    # runvm.py signals and waits for the exact child via Popen, including on HUP/TERM.
    # Preserve only PID and program for unrelated jobs on this shared machine.
    pgrep -a qemu-system | cut -d ' ' -f1-2 > "$D/qemu.after.txt"
    if pgrep -a qemu-system | grep -F -- "$RUN/_work/root.cpio" > "$D/qemu.remaining.txt"; then
        echo 'A replay VM is still active, preserving the workspace.' >&2
        exit 1
    fi
    rm -rf -- "$BASE/_work" || rc=1
    sha256sum -c out/sample.sha256 > "$D/sample.check" || rc=1
    echo "Replay logs: $D"
    exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT TERM HUP
ln -s "$D" "$RUN/out"
cp -p sample.fw "$RUN/sample.fw"
cp out/{inventory.sh,components.py,profile-info.sh,probe-first.sh,environment.sh,pack.sh,lab-init,observe,runvm.py,check-runs.py} "$D/"
for name in 01-vendor 02-network 03-profile 04-board 05-labid; do
    mkdir "$D/$name"
    for f in prepare.sh fw_printenv; do
        if [ -f "out/$name/$f" ]; then cp "out/$name/$f" "$D/$name/"; fi
    done
done
cd "$RUN"
sha256sum sample.fw > out/sample.sha256
pgrep -a qemu-system | cut -d ' ' -f1-2 > out/qemu.before.txt || :
bash out/inventory.sh
bash out/probe-first.sh
bash out/profile-info.sh
bash out/environment.sh
one_vm() {
    local name=$1
    shift
    bash out/pack.sh "$name" >"out/$name/pack.log" 2>&1
    python out/runvm.py "$name" "$@" >"out/$name/runner.log"
}
# Arguments are curl offsets in seconds after QEMU process launch.
one_vm 01-vendor 9 19 31
one_vm 02-network 13 24 38 51
one_vm 03-profile 14 27 42 62
one_vm 04-board 14 30 48 70
one_vm 05-labid 15 30 50 75
python out/check-runs.py
