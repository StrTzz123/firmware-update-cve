#!/bin/bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-08/out/commands.sh'
# Reruns go to new out/replay-* directories. --prepare-only checks extraction and packing without starting QEMU.
set -euo pipefail
case "${1:-}" in ""|--prepare-only) ;; *) exit 2;; esac
export B10_REPLAY="replay-$(date +%Y%m%d%H%M%S)-$$"
source "$HOME/lab_runs/B10-08/out/env.sh"
sha256sum -c "$S/sample.before.sha256"
test ! -L "$S"
mkdir "$O"
echo "Output $O"
# Atomic mkdir also prevents two runs sharing the same temporary tree.
mkdir "$W"
function check_b10_stopped() {
    if (pgrep -a qemu-system || :) | grep -F -e "$B/" -e '-name B10-08-'; then
        echo 'B10-08 VM still running' >&2; return 1
    fi
}
function finish_b10_run() {
    local status=$?
    trap - EXIT
    if test -f "$O/sample.before.sha256"; then
        bash "$S/finish.sh" || { cat "$O/cleanup.txt"; exit 1; }
    fi
    exit "$status"
}
trap finish_b10_run EXIT
check_b10_stopped
(pgrep -a qemu-system || :) | awk '{print $1,$2}' >"$O/qemu.before.txt"
bash "$S/prepare.sh"
if [[ ${1:-} == --prepare-only ]]; then
    bash "$S/pack.sh" stock
    bash "$S/pack.sh" adapted
    exit 0
fi
# First run the supplied harness. Like the manual run, take a separate curl sample while its VM is alive.
bash "$S/probe.sh" &
task=$!
for ((i=0;i<240;i++)); do
    kill -0 "$task" 2>/dev/null || break
    if [[ -s "$O/probe-qemu.argv" && -s "$O/probe-console.log" ]] &&
       grep -a -q '00000000:0050 .* 0A ' "$O/probe-console.log"; then
        port=$(sed -nE 's/.*hostfwd=tcp:127\.0\.0\.1:([0-9]+)-[0-9.]+:80,.*/\1/p' "$O/probe-qemu.argv")
        if [[ $port =~ ^[0-9]+$ ]] && ss -ltnp "sport = :$port" | grep -Fq "pid=$(cat "$O/probe-qemu.pid.txt"),"; then
            curl -q --noproxy '*' --max-time 6 -iSsv "http://127.0.0.1:$port/" >"$O/probe-curl.txt" 2>"$O/probe-curl.trace" || :
            break
        fi
    fi
    sleep 0.5
done
wait "$task" || echo "Check $O/boot.log"
check_b10_stopped
bash "$S/original.sh"
check_b10_stopped
for stage in stock adapted; do
    bash "$S/pack.sh" "$stage"
    if ! "$PY" "$S/run_vm.py" "$stage"; then
        echo "$stage did not reach its observation marker" >&2
        [[ $stage == stock ]] || exit 1
    fi
    check_b10_stopped
done
"$PY" "$S/verify.py" | tee "$O/verification.txt"
