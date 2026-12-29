#!/usr/bin/env bash
# Original session: ssh -o BatchMode=yes Tsinghua
# Replay on Tsinghua: bash ~/lab_runs/B05-05/out/commands.sh
# Add --history to include the timed DTB / SD tests before the live run.
# --prepare-only verifies all build steps for this specific UnsupportedArch sample.
# During the recorded run, commands ran in the original project directory, in
# the order below with --history. The auxiliary GETs were issued from a second
# SSH session (see get.sh). Replay folds those commands into the same run.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B05-05"
base=$PWD
umask 077
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
# Enforce a single local run. Original evidence is never overwritten.
if [[ -e _work || -L _work ]]; then echo 'Existing _work, leaving it untouched.' >&2; exit 1; fi
sha256sum -c out/sample.sha256
mkdir -m 700 _work
dest="$base/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
cleanup() {
    cd "$base"
    pgrep -a qemu-system > "$dest/qemu-after.txt" || :
    sha256sum -c out/sample.sha256 > "$dest/sample-check.txt"
    rm -rf -- "$base/_work"
}
mkdir -m 700 "$dest"
trap cleanup EXIT
pgrep -a qemu-system > "$dest/qemu-before.txt" || :
# Run from a private staging directory so relative out/ and _work/ keep their meanings.
cd _work
ln -s "$base/sample.fw" sample.fw
ln -s "$base/emu_boot_probe.py" emu_boot_probe.py
ln -s "$dest" out
cp "$base"/out/{prepare.sh,probe.sh,get.sh,fit.py,sd.py,board.py,native.sh,attempt.sh,observe-init.sh,observe.sh,run.py,split.py} "$dest/"
mkdir -p _work/tmp _work/cache
export TMPDIR=$PWD/_work/tmp XDG_CACHE_HOME=$PWD/_work/cache
cat emu_boot_probe.py >/dev/null
sha256sum sample.fw >out/sample.sha256
bash out/prepare.sh
bash out/probe.sh
cat out/boot.log
python out/fit.py >out/fit.txt
python out/sd.py >out/sd.log 2>&1
if [[ ${1:-} == --history ]]; then
    bash out/native.sh
    python out/board.py >out/board-first.txt
    bash out/attempt.sh board 32
    python out/board.py slow >out/board.txt
    bash out/attempt.sh slow 43
fi
python out/board.py slow observe >out/board-observe.txt
bash out/observe-init.sh
if [[ ${1:-} == --prepare-only ]]; then
    cmp "$base/out/layout.txt" out/layout.txt
    cmp "$base/out/fit.txt" out/fit.txt
    cmp "$base/out/board-observe.txt" out/board-observe.txt
    cmp "$base/out/init.diff" out/init.diff
    echo "Verified $dest"
    exit 0
fi
B05_EXTRA_GET=1 python out/run.py
python out/split.py
echo "Output $dest"
