#!/usr/bin/env bash
# On the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-25/out/commands.sh'
# Reproduce in a fresh out/replay-* directory. Original logs are kept.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B15-25"
export BASE="$PWD" WORK="$PWD/_work" PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
export TMPDIR="$WORK/tmp" XDG_CACHE_HOME="$WORK/cache" XDG_CONFIG_HOME="$WORK/config" XDG_STATE_HOME="$WORK/state"
export OUT
OUT="$BASE/out/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$"
src="$BASE/out"
sha256sum -c "$src/sample.sha256"
mkdir "$WORK"  # refuse to reuse a pre-existing directory
mkdir "$OUT"
finish_run() {
    local rc=$?
    trap - EXIT
    cd "$BASE"
    if pgrep -a qemu-system | grep -F -- "$WORK/" >/dev/null; then
        echo 'VM still present, preserving _work for diagnosis.' >&2
        exit 1
    fi
    rm -rf -- "$BASE/_work"
    if [ -f "$OUT/sample.sha256" ]; then bash "$src/verify.sh"; fi
    echo "$OUT"
    exit "$rc"
}
trap finish_run EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_STATE_HOME"
date -u >"$OUT/start.utc"
sha256sum sample.fw >"$OUT/sample.sha256"
pgrep -a qemu-system | cut -d' ' -f1-2 >"$OUT/qemu.before" || :
cat emu_boot_probe.py >/dev/null
HOME="$WORK" binwalk sample.fw >"$OUT/binwalk.txt" 2>&1
python "$src/unpack.py" >"$OUT/unpack.log"
HOME="$WORK" binwalk _work/unpacked/image.bin >"$OUT/binwalk-image.txt" 2>&1
# The helper's --rootfs argument is the actual unpacked directory, with one flat binary.
bash "$src/probe.sh" || test "$?" -eq 1
python -c 'import json,sys; assert json.load(open(sys.argv[1]))["outcome"]=="UnsupportedArch"' "$OUT/boot.json"
python "$src/make_elf.py"
run_one_vm() {
    local name=$1 elf=$2
    timeout -k 7s 150s python "$src/run_vm.py" "$name" 24Kc "$elf" >"$OUT/$name.run" 2>&1
    test "$(cat "$OUT/$name/exit.txt")" = 0
}
for name in malta24 pic masked clock24 clock_uart; do run_one_vm "$name" boot.elf; done
python "$src/clock_adapter.py" >"$OUT/clock_adapter.log"
bash "$src/layout.sh"
python "$src/inspect_boot.py" 800102ec+34 80010cc0+7c 80014c00+b8 80014d54+8c 80017794+20 807283f8+24 80727758+28 80263c28+20 80263f2c+50 801947f0+2c 802698bc+14 >"$OUT/boot-path.txt"
for name in clock_bsp clock_long clock_net; do run_one_vm "$name" clock.elf; done
bash "$src/collect.sh"
