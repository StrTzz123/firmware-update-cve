#!/usr/bin/env bash
# On Tsinghua: cd ~/lab_runs/B09-22 && bash out/commands.sh
# Replay in a separate directory so the original evidence survives.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-22"
project=$PWD
src=$project/out
export PY=$HOME/.conda/envs/iotverify/bin/python PYTHONDONTWRITEBYTECODE=1
sha256sum -c out/sample.sha256
if [[ ${1:-} == --verify ]]; then
  (cd out && sha256sum -c evidence.sha256)
  exit
fi
[[ $# == 0 || ${1:-} == --prepare-only ]] || exit 2
exec 9<"$src/commands.sh"
flock -n 9 || { echo 'Another B09-22 replay is active.' >&2; exit 1; }
BASE=$(mktemp -d "$src/replay-XXXXXXXX")
export BASE TMPDIR=$BASE/_work/tmp XDG_CACHE_HOME=$BASE/_work/cache
echo "Replay output: $BASE/out"
cd "$BASE"
mkdir -p out/arm01 "$TMPDIR" "$XDG_CACHE_HOME"
ln -s "$project/sample.fw" sample.fw
list_vm() {
  { pgrep -a qemu-system || true; } | awk '{print $1,$2,($0 ~ /B09-22-(vendor|arm0[12])/ ? "MATCH" : "unrelated")}'
}
cleanup() {
  cd "$BASE"
  list_vm >out/qemu.after
  sha256sum -c "$src/sample.sha256" >out/sample.check
  rm -rf -- "$BASE/_work"
  unlink sample.fw
}
trap cleanup EXIT
list_vm >out/qemu.before
if grep -q 'MATCH' out/qemu.before; then echo 'B09-22 VM already running.' >&2; exit 1; fi
cp "$src"/{inspect.sh,unpack.py,probe.sh,vendor.sh,packages.urls,packages.sha256,fetch.sh,build.sh,guest-init.sh,run.py,report.py} out/
cp "$src"/arm01/{guest-init.sh,run.py} out/arm01/
binwalk sample.fw >out/scan.log 2>&1
7z x -o_work/udx sample.fw >out/unzip.log 2>&1
for f in _work/udx/*.udx; do binwalk "$f" >"out/$(basename "$f").scan" 2>&1; done
bash out/inspect.sh >out/layout.txt 2>&1
# The helper runs from ~/IotAgentQemu. NoWebDaemon returns 1 and prints JSON only.
rc=0
bash out/probe.sh || rc=$?
cat out/boot.log
if [[ "$rc" == 0 ]]; then exit 0; fi
grep -q '"NoWebDaemon"' out/boot.json || exit "$rc"
qemu-system-arm -machine help >out/machines.txt
bash out/fetch.sh >out/packages.log 2>&1
if [[ ${1:-} == --prepare-only ]]; then
  bash out/build.sh >out/build.log 2>&1
  cmp _work/rootfs/usr/ix3000 _work/guest/usr/ix3000
  exit
fi
# Each child is waited for before starting the next. No host block devices are attached.
bash out/vendor.sh
bash out/build.sh out/arm01/guest-init.sh >out/arm01/build.log 2>&1
"$PY" out/arm01/run.py arm01
bash out/build.sh >out/build.log 2>&1
"$PY" out/run.py arm02
"$PY" out/report.py
cat out/result.json
