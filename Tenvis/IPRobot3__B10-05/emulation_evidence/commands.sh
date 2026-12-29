#!/usr/bin/env bash
# Run on Tsinghua: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-05/out/commands.sh'
# Default: all useful runs. A subset, e.g. "stock" or "static", is also accepted.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-05"
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export TMPDIR=$PWD/_work/tmp XDG_CACHE_HOME=$PWD/_work/cache
ulimit -c 0
sha256sum -c out/sample.sha256
if [ "$#" -eq 0 ]; then set -- stock motor media focus static; fi
for m in "$@"; do
    case $m in stock|motor|media|focus|static) ;; *) echo "Unknown mode: $m" >&2; exit 2;; esac
done
export B10_OUT="$PWD/out/replay_$(date +%Y%m%d_%H%M%S)_$$"
mkdir "$B10_OUT"
echo "Logs: $B10_OUT"
# Do not take ownership of an existing work tree.
mkdir _work
finish_run() {
    pgrep -a qemu-system >"$B10_OUT/pgrep.final.txt" || true
    if grep -qF -- '-name B10-05-' "$B10_OUT/pgrep.final.txt"; then
        echo "Guest still present, retaining working directory" >&2
        return 1
    fi
    rm -rf -- "$PWD/_work"
    sha256sum -c out/sample.sha256 >"$B10_OUT/sample.after.txt"
}
trap finish_run EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
pgrep -a qemu-system >"$B10_OUT/pgrep.before.txt" || true
if grep -qF -- '-name B10-05-' "$B10_OUT/pgrep.before.txt"; then exit 1; fi
bash out/prepare.sh
bash out/packages.sh >"$B10_OUT/packages.log" 2>&1
bash out/build.sh
for m in "$@"; do
    python out/vm.py "$m"
done
python out/verify.py | tee "$B10_OUT/verify.txt"
