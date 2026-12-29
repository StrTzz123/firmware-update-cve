#!/usr/bin/env bash
# Remote replay: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-12/out/commands.sh'
# Use "bash-migrate" for the second run, or "stock" for the original init scripts.
# Outputs go to a new subdirectory per invocation. The scripts under out/ stay in place.
# The initial manual run was stopped after the probes (300 s limit). This replay
# allows more time for the same service startup on a shared host.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-12"
export DIR=$PWD W=$PWD/_work PY=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache PYTHONDONTWRITEBYTECODE=1 GOCACHE=$W/cache/go LC_ALL=C
S=$DIR/out
sha256sum -c "$S/sample.sha256"
if pgrep -a qemu-system | grep -E ' -name B09-12-lab( |,|$)|/lab_runs/B09-12/'; then
    echo 'B09-12 already running' >&2; exit 1
fi
mode=${1:-stock}
case "$mode" in stock|bash-migrate) ;; *) echo 'usage: commands.sh [stock|bash-migrate]' >&2; exit 2;; esac
export O="$S/$mode-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$O"
cp "$S"/{init,watch,sample.sha256} "$O/"
mkdir "$W" # fail before installing cleanup if there is pre-existing work
supervisor=
finish() {
    trap - EXIT HUP INT TERM
    if [[ -n "$supervisor" ]]; then
        touch "$W/stop"
        wait "$supervisor" || :
    fi
    if pgrep -a qemu-system | grep -E ' -name B09-12-lab( |,|$)|/lab_runs/B09-12/'; then
        echo "VM remains, keeping _work" >&2
        return 1
    fi
    rm -rf -- "$DIR/_work"
    bash "$S/confirm.sh"
    cat "$O/cleanup.txt"
}
trap finish EXIT
trap 'exit 130' HUP INT TERM
mkdir "$W/tmp" "$W/cache"
echo "Output in $O"
bash "$S/extract.sh"
bash "$S/layout.sh"
sha256sum _work/rootfs/home/httpd/css/management.css >"$O/css.sha256"
bash "$S/platform.sh"
bash "$S/probe.sh"
cat "$O/boot.log"
if [[ $mode == bash-migrate ]]; then bash "$S/prepare-bash.sh"; fi
bash "$S/build.sh"
VM_TIMEOUT=760 "$PY" "$S/start.py" >"$O/vm.log" 2>&1 &
supervisor=$!
# Wait for actual guest readiness. A hostfwd socket alone is insufficient.
for ((i=0; i<285; i++)); do
    kill -0 "$supervisor" 2>/dev/null || break
    if grep -aqE '(:443[[:space:]]+.*LISTEN)' "$O/console.log" "$O/guest.log" 2>/dev/null &&
       grep -aqF 'inet 192.168.76.10/' "$O/console.log" "$O/guest.log" 2>/dev/null; then
        sleep 42
        break
    fi
    sleep 2
done
"$PY" "$S/snapshot.py" || :
"$PY" "$S/capture.py"
bash "$S/compat.sh"
"$PY" "$S/snapshot.py"
touch "$W/stop"
wait "$supervisor"
supervisor=
"$PY" "$S/report.py"
