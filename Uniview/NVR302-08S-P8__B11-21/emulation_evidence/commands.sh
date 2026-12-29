#!/usr/bin/env bash
# Run on Tsinghua: bash ~/lab_runs/B11-21/out/commands.sh [--final-only]
# The default reproduces the harness and three sequential custom boots. Only the
# temporary staging path and dynamic host ports differ from the recorded commands.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B11-21"
top=$PWD
umask 077
ulimit -c 0
case "${1:-}" in ""|--final-only) ;; *) echo 'Usage: commands.sh [--final-only]' >&2; exit 2 ;; esac
sha256sum -c out/sample.sha256
live_jobs() { pgrep -a qemu-system | grep -F "$top/" || true; }
if [ -n "$(live_jobs)" ]; then echo 'Existing B11-21 QEMU, not starting a second VM.' >&2; exit 1; fi
# Preserve the original out/ and refuse to reuse any existing _work directory.
mkdir "$top/_work"
dest=$(mktemp -d "$top/out/replay.XXXXXX")
echo "Output in $dest"
cleanup() {
    cd "$top"
    if [ -z "$(live_jobs)" ]; then
        rm -rf -- "$top/_work"
    else
        echo 'VM still active, temporary files retained.' >&2
    fi
    { date -Is; echo 'pgrep -a qemu-system (only B11-21 matches below)'; live_jobs; sha256sum -c out/sample.sha256; } >"$dest/cleanup.txt"
}
trap cleanup EXIT
source "$top/out/env.sh"
mkdir -p "$TMPDIR" "$top/_work/run/_work"
export LAB="$top/_work/run"
ln -s "$dest" "$LAB/out"
ln -s "$top/sample.fw" "$LAB/sample.fw"
ln -s "$top/emu_boot_probe.py" "$LAB/emu_boot_probe.py"
cp "$top"/out/{extract.sh,layout.sh,platform.sh,build.sh,bootstrap.sh,observe.sh,modprobe.sh,ports.inc,diag.inc,diag-final.inc,diag.sh,qemu-harness.py,unpack.py,make_ram.py,run_arm.py,check.py,sample.sha256} "$dest/"
export IOT_QEMU_ARM="$LAB/out/qemu-harness.py"
cd "$LAB"
bash out/extract.sh
if [ "${1:-}" != --final-only ]; then
    # Original non-staged invocation is also in harness.sh. The wrapper records
    # serial output and adds restrict=on to this local-only QEMU user network.
    (
        cd ~/IotAgentQemu
        ~/.conda/envs/iotverify/bin/python ~/lab_runs/B11-21/emu_boot_probe.py --help >"$LAB/out/boot-help.txt"
        rc=0
        ~/.conda/envs/iotverify/bin/python ~/lab_runs/B11-21/emu_boot_probe.py --rootfs "$LAB/_work/latest/rootfs" --probe "GET /" --json "$LAB/out/boot.json" >"$LAB/out/boot.log" 2>&1 || rc=$?
        echo "$rc" >"$LAB/out/boot.exit"
    ) &
    worker=$!
    # Independently collect the same curl request while the helper owns its VM.
    while kill -0 "$worker" 2>/dev/null; do
        if [ -s out/harness-argv.txt ] && grep -aq 'usr/sbin/httpd' out/harness-console.log 2>/dev/null; then
            hp=$(sed -nE 's/.*hostfwd=tcp:127.0.0.1:([0-9]+)-192.168.0.1:80,.*/\1/p' out/harness-argv.txt | tail -1)
            if [ -n "$hp" ] && [[ "$(live_jobs)" == *"127.0.0.1:$hp-192.168.0.1:80,"* ]]; then
                sleep 1
                rc=0
                if [[ "$(live_jobs)" == *"127.0.0.1:$hp-192.168.0.1:80,"* ]]; then
                    curl -q --noproxy '*' -iv --max-time 5 -H 'Host: 192.168.0.1' "http://127.0.0.1:$hp/" >out/harness-curl.raw 2>out/harness-curl.log || rc=$?
                    echo "$rc" >out/harness-curl.exit
                fi
                break
            fi
        fi
        sleep 1
    done
    wait "$worker"
    modes=(stock ports final)
else
    modes=(final)
fi
for mode in "${modes[@]}"; do
    test -z "$(live_jobs)"
    bash out/build.sh "$mode"
    rc=0
    python -u out/run_arm.py "$mode" "$mode" >"out/$mode-run.log" 2>&1 || rc=$?
    cat "out/$mode-run.log"
    if [ "$mode" = final ] && [ "$rc" -ne 0 ]; then exit "$rc"; fi
    test -z "$(live_jobs)"
done
python out/check.py | tee out/verification.txt
