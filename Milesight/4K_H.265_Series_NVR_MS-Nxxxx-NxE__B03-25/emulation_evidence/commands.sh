#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-25/out/commands.sh'
# 在同一实验目录复现。默认串行跑全部阶段，--prepare 只准备，--check 只核对本次归档。
set -euo pipefail
umask 077
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
cd "$HOME/lab_runs/B03-25"
B=$PWD
S=$B/out
PY="$HOME/.conda/envs/iotverify/bin/python"
sha256sum -c "$S/sample.sha256"
case "${1:-all}" in
  --check)
    (cd "$S"; sha256sum --quiet -c manifest.sha256)
    echo "Archive verified."
    exit 0;;
  --prepare|all) ;;
  *) echo 'Usage: bash out/commands.sh [--check|--prepare|all]' >&2; exit 2;;
esac
# 本次的命令使用 B=$HOME/lab_runs/B03-25，W=$B/_work，O=$B/out。
# 回放时另建目录，避免覆盖原日志。共用样本和原探测程序。
exec 9<"$S/commands.sh"
flock -n 9 || { echo 'B03-25 replay already running' >&2; exit 1; }
if pgrep -a qemu-system | grep 'B03-25'; then echo 'B03-25 VM already running' >&2; exit 1; fi
R=$(mktemp -d "$S/replay.XXXXXXXX")
echo "Replay: $R/out"
cd "$R"
W=$R/_work
O=$R/out
mkdir -p "$W/tmp" "$W/cache" "$O"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache"
vm_list() {
  { pgrep -a qemu-system || :; } | awk '{n=$2;sub(/.*\//,"",n); print $1,n,($0 ~ /B03-25/ ? "B03-25" : "unrelated")}'
}
vm_list >"$O/qemu.before.txt"
finish() {
  rc=$?
  trap - EXIT
  vm_list >"$O/qemu.after.txt"
  if grep -q ' B03-25$' "$O/qemu.after.txt"; then
    echo 'B03-25 process still visible. Kept replay scratch files.' >&2
    exit 1
  fi
  cd "$B"
  rm -rf -- "$R/_work"
  unlink "$R/sample.fw"
  sha256sum -c "$S/sample.sha256" >"$O/sample.check.txt"
  exit "$rc"
}
ln -s "$B/sample.fw" "$R/sample.fw"
trap finish EXIT
cp "$S"/{split.py,layout.sh,config.sh,kernel.sh,images.py,modules.sh,getfs.sh,vendor.sh,vendor-event.py,S02virt,observe,prepare.sh,run.py,S98web,extra.sh,compare.py,inputs.sha256} "$O/"
(cd "$HOME/IotAgentQemu" && "$PY" "$B/emu_boot_probe.py" --help) >"$O/probe-help.txt" 2>&1
7z x -o_work sample.fw >out/extract.log
HOME="$W" binwalk "$W/MSFImage_78.9.0.19-r9" >out/binwalk.txt 2>&1
python out/split.py >out/partitions.txt
tar -tvf _work/fs.raw >out/files.txt
mkdir _work/rootfs
tar --no-same-owner -pxf _work/fs.raw -C _work/rootfs 2>>out/extract.log
bash out/layout.sh >out/layout.txt 2>&1
bash out/config.sh >out/startup.txt
status=0
(
  cd "$HOME/IotAgentQemu"
  "$PY" "$B/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1
) || status=$?
echo "$status" >out/boot.exit
# UnsupportedArch 分支只向 stdout 打印 JSON。
if [[ ! -s out/boot.json ]] && python -c 'import json;json.load(open("out/boot.log"))'; then
  cp out/boot.log out/boot.json
fi
bash out/kernel.sh >out/kernel.log 2>&1
python out/images.py
bash out/modules.sh >out/modules.log 2>&1
bash out/getfs.sh >out/fsmodules.log 2>&1
(cd _work; sha256sum -c ../out/inputs.sha256) >out/inputs.check.txt
if [[ ${1:-all} == --prepare ]]; then
  (cd _work/rootfs; find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0 >../vendor.cpio)
  bash out/prepare.sh >out/prepare.log 2>&1
  bash out/extra.sh >out/extra.log 2>&1
  cpio -it <_work/guest.cpio >out/cpio-base.txt 2>out/cpio-base.log
  cpio -it <_work/overlay.cpio >out/cpio-overlay.txt 2>out/cpio-overlay.log
  grep -E 'S02virt|S98web|lab/observe' out/cpio-overlay.txt
  echo 'Images prepared and checked. No manual QEMU run.'
  exit 0
fi
# 以下各次运行相互独立，前一次进程退出后才执行下一次。
bash out/vendor.sh >out/vendor-run.log 2>&1
bash out/prepare.sh >out/prepare.log 2>&1
python out/run.py native --duration 65 >out/native-run.log 2>&1
bash out/extra.sh >out/extra.log 2>&1
python out/run.py web --p2 --duration 103 >out/web-run.log 2>&1
python out/compare.py >out/response-check.txt
for f in console.log diagnostics.log netstat.txt forwarded.txt result.json; do
  if [[ -f "out/web/$f" ]]; then cp "out/web/$f" out/; fi
done
python out/vendor-event.py >out/vendor-event.log
cat out/boot.log out/response-check.txt
