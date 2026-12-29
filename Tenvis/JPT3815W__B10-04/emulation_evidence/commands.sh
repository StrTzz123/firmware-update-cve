#!/usr/bin/env bash
# On Tsinghua: bash ~/lab_runs/B10-04/out/commands.sh [full|web]
# full runs the harness, then the five Malta profiles in sequence.
# web rebuilds from sample.fw and runs only the final compatibility profile.
set -euo pipefail
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
cd "$HOME/lab_runs/B10-04"
LAB=$PWD
export PYTHONDONTWRITEBYTECODE=1
unset LAB_PORT
case "${1:-full}" in full|web) profile=${1:-full};; *) echo 'Use full or web' >&2; exit 2;; esac
duration=${B10_SECONDS:-90}
[[ $duration =~ ^[1-9][0-9]*$ ]] || exit 2
exec 9<"$LAB/out"
flock -n 9 || { echo "B10-04 is busy" >&2; exit 1; }
active_lab_vm(){ pgrep -a qemu-system | awk -v d="$LAB/" 'index($0,d){print; ok=1} END{exit !ok}'; }
if active_lab_vm; then echo 'Existing B10-04 VM' >&2; exit 1; fi
sha256sum -c out/malta/sha256.before
tag="replay-$(date +%Y%m%d-%H%M%S)-$$"
O="$LAB/out/$tag"
mkdir "$O"
echo "Recording this run in $O"
# Copy the recipe with a fresh output path, keeping the recorded run intact.
for name in env.sh probe.sh probe-qemu.sh launch.py build-dev.sh build-net.sh metadata.sh; do
    sed "s@out/malta@out/$tag@g" "out/malta/$name" > "$O/$name"
done
cp out/malta/{devices.c,netinit.go,early,observe,observe-long,switch,decode.py,guest-ss.py} "$O/"
source "$O/env.sh"
mkdir "$LAB/_work"
finish_lab(){
    local rc=$?
    trap - EXIT
    set +e
    # Preserve evidence but keep unrelated command lines out of the log.
    pgrep -a qemu-system | awk -v d="$LAB/" '{print $1,$2,(index($0,d)?"B10-04":"other")}' > "$O/qemu.after"
    if active_lab_vm; then
        echo "VM still using this directory, leaving its files in place" >&2
        rc=1
    else
        rm -rf -- "$LAB/_work/b4"
        rmdir "$LAB/_work" || rc=1
    fi
    sha256sum sample.fw > "$O/sha256.after"
    cmp "$O/sha256.before" "$O/sha256.after" || rc=1
    exit "$rc"
}
trap finish_lab EXIT
if [ "$profile" = web ]; then
    sed -i '/^install -m 755 /i exit 0' "$O/probe.sh"
fi
# probe.sh reconstructs permissions and links and records file + readelf -h.
# In full mode it next calls emu_boot_probe.py --probe "GET /" from ~/IotAgentQemu.
bash "$O/probe.sh" > "$O/run-probe.log" 2>&1
bash "$O/metadata.sh"
bash "$O/build-net.sh"
bash "$O/build-dev.sh"
run_guest(){
    local mode=$1 secs=$2 rc=0
    if active_lab_vm; then return 1; fi
    LAB_SECONDS="$secs" "$PY" "$O/launch.py" "$mode" || rc=$?
    if ((rc)); then
        case "$mode" in
            flat|idle) grep -q 'reboot: Restarting system' "$O/$mode/console.log" || return "$rc";;
            *) return "$rc";;
        esac
    fi
    "$PY" "$O/decode.py" "$O/$mode"
    "$PY" "$O/guest-ss.py" "$O/$mode"
}
if [ "$profile" = full ]; then
    run_guest stock 33
    run_guest model 37
    run_guest flat 44
    run_guest idle 78
fi
run_guest keys "$duration"
cat "$O/keys/run.json"
grep -q '^HTTP/' "$O/keys/probes.txt"
