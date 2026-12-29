#!/usr/bin/env bash
# On Tsinghua via ssh -o BatchMode=yes Tsinghua
# bash ~/lab_runs/B05-07/out/commands.sh [all|web|minimal|baseline|cold]
# all reproduces the investigation. A named profile replays just that custom guest.
set -euo pipefail
umask 077
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
export LAB="$HOME/lab_runs/B05-07"
cd "$LAB"
export WORK="$LAB/_work"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 LC_ALL=C
export TMPDIR="$WORK/tmp" XDG_CACHE_HOME="$WORK/cache"
profile=all
if [ "$#" -gt 0 ]; then profile=$1; fi
case "$profile" in all|baseline|web|cold|minimal) ;; *) exit 2;; esac
[ ! -L out ] && [ -d out ] || exit 2
if pgrep -a qemu-system | grep -F "$LAB/"; then echo "B05-07 is busy" >&2; exit 2; fi
# Each replay keeps its own evidence. Refuse an existing work directory.
mkdir "$WORK"
export OUT="$LAB/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
cleanup() {
    status=$?
    trap - EXIT
    cd "$LAB" || exit 2
    if [ -d "$OUT" ]; then
        pgrep -a qemu-system | cut -c1-100 > "$OUT/qemu_after.txt" || :
        sha256sum sample.fw > "$OUT/sample.after.sha256"
    fi
    if pgrep -a qemu-system | grep -F "$LAB/"; then
        echo "B05-07 VM still present. Work files retained." >&2; exit 2
    fi
    rm -rf -- "$LAB/_work"
    exit "$status"
}
trap cleanup EXIT
mkdir "$OUT" "$TMPDIR" "$XDG_CACHE_HOME"
printf 'Artifacts in %s\n' "$OUT"
cp out/{unpack.py,layout.sh,board.sh,probe.sh,native.sh,init.sh,observe.sh,pack.py,run_vm.py} "$OUT/"
pgrep -a qemu-system | cut -c1-100 > "$OUT/qemu_before.txt" || :
cat emu_boot_probe.py >/dev/null
{ date -Is; uname -ms; stat -c '%n %s bytes %A' sample.fw; sha256sum sample.fw; file sample.fw; od -Ax -tx1z -N 224 sample.fw; } >"$OUT/sample.txt"
echo '25678cabb36c302ec6fcaeb4de7c2fc9ced884478842c2335684d27b2674e454  sample.fw' | sha256sum -c -
binwalk sample.fw >"$OUT/binwalk.txt" 2>&1
python "$OUT/unpack.py"
jefferson -d _work/rootfs _work/root.jffs2 >"$OUT/unpack.log" 2>&1
bash "$OUT/layout.sh" >"$OUT/layout.txt"
bash "$OUT/board.sh"
if [ "$profile" = all ]; then
    # cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B05-07/emu_boot_probe.py --rootfs "$WORK/rootfs" --probe "GET /" --json "$OUT/boot.json" >"$OUT/boot.log" 2>&1
    bash "$OUT/probe.sh"
    cat "$OUT/boot.log"
    bash "$OUT/native.sh"
    profiles='baseline web cold minimal'
else
    profiles=$profile
fi
for mode in $profiles; do
    python "$OUT/pack.py" "$mode"
    python "$OUT/run_vm.py" "$mode"
    rm -f -- "$WORK/$mode.cpio"
done
for selected in minimal web cold baseline; do
    if [ -s "$OUT/$selected/console.log" ]; then
        for item in console.log netstat.txt probes.txt interfaces.txt host-ss.txt; do
            if [ -f "$OUT/$selected/$item" ]; then cp "$OUT/$selected/$item" "$OUT/"; fi
        done
        break
    fi
done
echo '25678cabb36c302ec6fcaeb4de7c2fc9ced884478842c2335684d27b2674e454  sample.fw' | sha256sum -c -
