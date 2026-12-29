#!/usr/bin/env bash
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-25/out/commands.sh'
# Replay only the diagnostic path and two final runs, preserving all original logs.
# The individual historical QEMU command lines are in out/<label>/command.txt.
set -euo pipefail
umask 077
ulimit -c 0
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1 PY="$HOME/.conda/envs/iotverify/bin/python"
cd "$HOME/lab_runs/B10-25"
LAB="$PWD"
sha256sum -c out/sample.sha256
if [[ ${1:-} == --verify ]]; then
    "$PY" out/verify.py
    exit
fi
[[ $# == 0 ]] || { echo "usage: bash out/commands.sh [--verify]" >&2; exit 2; }
# Never reuse or remove a pre-existing work directory.
mkdir "$LAB/_work"
cleanup() {
    cd "$LAB"
    rm -rf -- "$LAB/_work"
    sha256sum -c out/sample.sha256
    (pgrep -a qemu-system || :) | awk '{print $1,$2,($0 ~ /B10-25-/ ? "B10-25" : "other")}'
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
run=$(mktemp -d "$LAB/out/replay-XXXXXXXX")
echo "Results in $run"
cp out/{unpack.py,layout.sh,boot_vm.py,board.c,nor.h,chip.h,schan.h} "$run/"
# Stage relative names here so the original out/ is never overwritten.
cd "$LAB/_work"
ln -s "$run" out
cp "$LAB/sample.fw" sample.fw
mkdir -p _work/{tmp,cache,config}
export TMPDIR="$PWD/_work/tmp" XDG_CACHE_HOME="$PWD/_work/cache" XDG_CONFIG_HOME="$PWD/_work/config"
date -Is >out/start.txt
sha256sum sample.fw >out/sample.sha256
(pgrep -a qemu-system || :) | awk '{print $1,$2}' >out/qemu.before
"$PY" "$LAB/emu_boot_probe.py" --help >out/help.txt
HOME="$PWD/_work" binwalk sample.fw >out/binwalk.txt 2>&1
"$PY" -u out/unpack.py >out/unpack.log 2>&1
HOME="$PWD/_work" binwalk _work/unpacked/system.bin >out/binwalk-system.txt 2>&1
bash out/layout.sh
root="$PWD/_work/unpacked"
rc=0
(cd "$HOME/IotAgentQemu" && "$PY" "$LAB/emu_boot_probe.py" --rootfs "$root" --probe "GET /" --json "$run/boot.json" >"$run/boot.log" 2>&1) || rc=$?
echo "$rc" >out/boot.exit
if [[ ! -s out/boot.json ]] && "$PY" -m json.tool out/boot.log >/dev/null 2>&1; then cp out/boot.log out/boot.json; fi
# The board plugin uses host-build-specific QEMU interfaces. Check the exact binary.
sha256sum -c "$LAB/out/qemu.sha256"
gcc -Wall -O2 -shared -fPIC out/board.c -o _work/board.so
board=(--mask-pic --wire --flash --cmic --mem 128M --schan --raw-sys)
timeout -k 6 55 "$PY" out/boot_vm.py rom --label rom_sys --seconds 30 "${board[@]}" >out/rom_sys.run 2>&1
timeout -k 6 60 "$PY" out/boot_vm.py system --label full --seconds 35 "${board[@]}" --http >out/full.run 2>&1
cp out/full/console.log out/console.log
cp out/full/ss.raw out/netstat.txt
cp out/full/curl.stderr out/probes.txt
cp out/full/curl.stdout out/response.raw
date -Is >out/end.txt
(pgrep -a qemu-system || :) | awk '{print $1,$2,($0 ~ /B10-25-/ ? "B10-25" : "other")}' >out/qemu.after
sha256sum -c out/sample.sha256
