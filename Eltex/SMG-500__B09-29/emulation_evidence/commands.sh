#!/usr/bin/env bash
# From a workstation: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-29/out/commands.sh'
# Default: repeat the helper + successful configuration in a new out/replay-*.
# --all: also repeat the three kernel comparisons and two unmodified network runs.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-29"
export W="$PWD/_work" O="$PWD/out"
source "$PWD/out/verify/env.sh"
sha256sum -c "$S/sample.sha256"
sha256sum -c "$S/helper.sha256"
case "${1:-}" in
  --record)
    # One-time primary run, only after backing up the previous common filenames.
    test -d "$O/prior" && test ! -e "$O/lab-web" && test ! -e "$O/boot.json" || exit 2
    ;;
  ''|--all) O=$(mktemp -d "$B/out/replay-XXXXXXXX");;
  *) echo 'usage: bash out/commands.sh [--all]' >&2; exit 2;;
esac
echo "Output $O"
mkdir "$W" || { echo 'Another run or existing _work. Left untouched.' >&2; exit 1; }
finish_run() {
    local rc=$?
    trap - EXIT
    if bash "$S/check.sh" after; then
        rm -rf -- "$B/_work"
        test ! -e "$B/_work" && echo 'Deleted _work' >> "$O/qemu-after.txt"
    else
        echo 'QEMU still active. Leaving its disk intact.' >&2
        rc=1
    fi
    sha256sum -c "$S/sample.sha256" >"$O/sample-check.txt" || rc=1
    exit "$rc"
}
trap finish_run EXIT
bash "$S/check.sh" before
# prepare.sh runs emu_boot_probe.py from ~/IotAgentQemu and preserves any traceback.
bash "$S/prepare.sh" > "$O/prepare.log" 2>&1
cat "$O/prepare.log"
if [ "${1:-}" = --all ]; then
    bash "$S/early.sh" > "$O/early.log" 2>&1
fi
bash "$S/disk-virtio.sh" > "$O/disk.log" 2>&1
run_guest() {
    local trial=$1 init=$2
    bash "$S/ram.sh" "$S/$init" >"$O/$trial-ram.log" 2>&1
    "$PY" "$S/launch.py" "$trial" >"$O/$trial.log" 2>&1
    cat "$O/$trial.log"
}
if [ "${1:-}" = --all ]; then
    run_guest dual-nic guest-init-first
    run_guest management guest-init
fi
run_guest lab-web guest-init-web
"$PY" "$S/collect.py"
