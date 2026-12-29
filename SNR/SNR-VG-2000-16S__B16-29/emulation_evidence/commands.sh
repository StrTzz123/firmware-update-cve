#!/bin/bash
# Usage from the client:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-29/out/commands.sh'
# A replay has its own directory so it cannot overwrite the first run.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-29"
base=$PWD
mode=${1:-all}
case "$mode" in all|--web) ;; *) echo 'usage: commands.sh [all|--web]' >&2; exit 2 ;; esac
exec 9< "$base/out/commands.sh"
flock -n 9 || exit 1
sha256sum -c out/sample.sha256
LAB=$(mktemp -d "$base/out/replay-XXXXXXXX")
export LAB
echo "Replay directory $LAB"
mkdir "$LAB/out" "$LAB/_work"
ln -s "$base/sample.fw" "$base/emu_boot_probe.py" "$LAB/"
cp out/*.py out/*.sh out/armhf-packages.txt out/network.cfg out/sample.sha256 "$LAB/out/"
cd "$LAB"
export TMPDIR="$LAB/_work" XDG_CACHE_HOME="$LAB/_work/cache" PYTHONDONTWRITEBYTECODE=1
cleanup() {
    cd "$LAB" || return
    pgrep -a qemu-system | grep -F "$LAB/" > out/qemu-after.txt || true
    if [ ! -s out/qemu-after.txt ]; then rm -rf -- "$LAB/_work"; fi
    sha256sum -c out/sample.sha256
}
trap cleanup EXIT
( cd "$HOME/IotAgentQemu" && "$HOME/.conda/envs/iotverify/bin/python" "$LAB/emu_boot_probe.py" --help )
bash out/extract.sh
bash out/profile.sh rootfs boot
bash out/inspect.sh
bash out/fetch.sh > out/packages.log 2>&1
bash out/stage.sh
bash out/profile.sh guest staged
install -m755 out/guest-init-baseline.sh _work/guest/init
if [ "$mode" = all ]; then bash out/pack-run.sh baseline; fi
install -m755 out/guest-init-compat.sh _work/guest/init
bash out/compat.sh > out/compat-build.txt
if [ "$mode" = all ]; then bash out/pack-run.sh compat; fi
bash out/softdog.sh > out/softdog.log 2>&1
touch _work/guest/opt/trace-start
install -m755 out/guest-init-watchdog.sh _work/guest/init
if [ "$mode" = all ]; then bash out/pack-run.sh watchdog; fi
install -m755 out/guest-init-trace.sh _work/guest/init
if [ "$mode" = all ]; then bash out/pack-run.sh trace; fi
install -m755 out/guest-init-legacy.sh _work/guest/init
if [ "$mode" = all ]; then bash out/pack-run.sh legacy; fi
bash out/board-prepare.sh > out/board-prepare.log 2>&1
python out/virt-spi.py >> out/board-prepare.log
install -m755 out/board-init.sh _work/guest/opt/board-init.sh
install -m755 out/guest-init-board.sh _work/guest/init
if [ "$mode" = all ]; then bash out/pack-run.sh board; fi
bash out/ready.sh
if [ "$mode" = all ]; then bash out/pack-run.sh ready; fi
install -m755 out/guest-init-confirm.sh _work/guest/init
if [ "$mode" = all ]; then bash out/pack-run.sh confirm; fi
bash out/configure.sh
bash out/pack-run.sh network
if [ "$mode" = all ]; then
    python out/record-run.py baseline compat watchdog trace legacy board ready confirm network
else
    python out/record-run.py network
fi
