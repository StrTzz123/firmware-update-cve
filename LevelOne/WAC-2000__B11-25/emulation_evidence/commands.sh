#!/usr/bin/env bash
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B11-25/out/commands.sh'
# Run exclusively in ~/lab_runs/B11-25 on Tsinghua. Preserve previous logs.
set -euo pipefail
umask 077
mode=${1:-all}
case "$mode" in
    all|full) ;;
    *) echo "Usage: bash out/commands.sh [all|full]" >&2; exit 2;;
esac
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B11-25"
export B="$PWD" W="$PWD/_work" P="$HOME/.conda/envs/iotverify/bin/python"
S="$B/out"
sha256sum -c "$S/sample.sha256"
test ! -L "$S"
if pgrep -a qemu-system | grep -F -- "$B/"; then echo 'B11-25 VM already running' >&2; exit 1; fi
mkdir "$W"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config"
export PYTHONDONTWRITEBYTECODE=1 GOENV=off GOTELEMETRY=off GOCACHE="$W/cache/go-build" GOTMPDIR="$W/tmp"
R="$S/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$"
export O="$R"
list_qemu(){
    date -u
    { pgrep -a qemu-system || true; } | awk -v p="$B/" 'index($0,p) {print;next} {print $1,$2}'
}
cleanup(){
    set +e
    # Only consider a PID created for THIS replay, and verify its initrd directory.
    for file in "$R/harness.pid.txt" "$W/vm.pid"; do
        [ -f "$file" ] || continue
        pid=$(cat "$file")
        [[ $pid =~ ^[0-9]+$ ]] || continue
        if pgrep -a qemu-system | awk -v n="$pid" -v p="$W/" '$1==n && index($0,p) {found=1} END{exit !found}'; then
            kill -TERM "$pid"
            for _ in {1..40}; do kill -0 "$pid" 2>/dev/null || break; sleep .2; done
        fi
    done
    list_qemu > "$R/pgrep-after.txt"
    if grep -F -- "$W/" "$R/pgrep-after.txt"; then echo 'VM is still using _work' >&2; exit 1; fi
    rm -rf -- "$W"
    sha256sum -c "$S/sample.sha256" > "$R/integrity.txt" || exit 1
}
mkdir "$R"
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
mkdir "$W"/{tmp,cache,config}
list_qemu > "$R/pgrep-before.txt"
sha256sum sample.fw > "$R/sample.sha256"
cp "$S/harness-qemu" "$R/"
echo "Output: $R"
bash "$S/unpack.sh"
bash "$S/layout.sh"
bash "$S/components.sh"
if [ "$mode" = all ]; then bash "$S/harness.sh" || echo "See boot.log and boot.status in $R" >&2; fi
run_malta(){
    export B11_BOARD="$1" O="$2"
    mkdir -p "$O"
    "$P" "$S/malta/pack.py"
    "$P" "$S/malta/run.py" > "$O/malta.log" 2>&1
    "$P" "$S/check-pages.py" | tee "$O/page-checks.txt"
}
if [ "$mode" = all ]; then
    run_malta 0 "$R/base"
    run_malta 1 "$R/board"
    run_malta 2 "$R/board2"
    run_malta 3 "$R/early"
    run_malta 4 "$R/trace"
    run_malta 5 "$R/trace2"
fi
run_malta 6 "$R"
"$P" "$S/summary.py" > "$R/runs.tsv"
