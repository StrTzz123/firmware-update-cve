#!/usr/bin/env bash
# 远端执行  ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-26/out/commands.sh'
# 默认复现原厂、诊断与两种 EFI 对照。加 all 顺序复现故障与对照组。加 unpack 仅复核解包及探测工具。
# 2026-12-28 原始记录的 cwd 是 ~/lab_runs/B02-26。重跑在临时子目录完成，独立保存结果。
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
cd "$HOME/lab_runs/B02-26"
base="$PWD"
mode=${1:-normal}
case "$mode" in normal|all|unpack) ;; *) echo 'usage: commands.sh [normal|all|unpack]' >&2; exit 2;; esac
umask 077
mkdir "$base/_work"
run=$(mktemp -d "$base/out/replay-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
echo "$run"
cleanup(){
  cd "$base"
  pgrep -a qemu-system | awk -v pat="$base/" 'index($0,pat) && index($0,"B02-26-")' >"$run/qemu-left.txt" || true
  if [[ -s "$run/qemu-left.txt" ]]; then echo 'VM still active' >&2; return 1; fi
  rm -rf -- "$base/_work"
  sha256sum -c "$base/out/sample.before.sha256" | tee "$run/sha256-check.txt"
}
trap cleanup EXIT
cp "$base"/out/{*.py,*.sh} "$run/"
cd _work
ln -s ../sample.fw sample.fw
ln -s "$run" out
mkdir -p _work/{tmp,cache,rootfs}
export TMPDIR="$PWD/_work/tmp" XDG_CACHE_HOME="$PWD/_work/cache"
sha256sum sample.fw >out/sample.before.sha256
file sample.fw
cat "$base/emu_boot_probe.py" > /dev/null
binwalk sample.fw >out/binwalk.txt 2>&1
python out/extract.py >out/sections.txt
gzip -t _work/svr_image.gz >out/gzip-test.log 2>&1 || true
7z l _work/svr_image.gz >out/7z.log 2>&1 || true
debugfs -R 'rdump / _work/rootfs' _work/rootfs.img >out/rdump.log 2>&1
bash out/inventory.sh
python out/collect.py layout
# 原次使用 --rootfs ~/lab_runs/B02-26/_work/rootfs，--json ~/lab_runs/B02-26/out/boot.json。
rootfs="$PWD/_work/rootfs"
rc=0
( cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B02-26/emu_boot_probe.py \
   --rootfs "$rootfs" --probe "GET /" --json "$run/boot.json" ) >out/boot.log 2>&1 || rc=$?
echo "$rc" >out/boot.exit
if [[ ! -e out/boot.json ]]; then
  python -m json.tool out/boot.log >/dev/null
  cp out/boot.log out/boot.json
fi
cat out/boot.log
if [[ $mode = unpack ]]; then exit 0; fi
bash out/dom.sh >out/dom.log 2>&1
# 每轮完整参数由 run.py 写入 out/<tag>/qemu.cmd。仅运行本脚本所启动的一个虚拟机。
# 两个网卡均 restrict=on，curl 只连本轮 QEMU 绑定的 127.0.0.1 端口。
run_vm(){
  local tag=$1 duration=$2 image=$3 extra=${4:-}
  INITRD="$image" EXTRA="$extra" ACCEL=kvm GUEST=192.168.1.108 python out/run.py "$tag" "$duration" >"out/$tag.run.log" 2>&1
  cat "out/$tag.run.log"
}
if [[ $mode = all ]]; then
  run_vm baseline 55 rootfs.gz
  run_vm stock 60 rootfs.gz
  # 原次上限 70 秒，出现内核 panic 后用 touch _work/stop 收尾，实际约 15 秒。
  run_vm pcie 15 rootfs.gz
fi
run_vm factory 75 svr_image.gz
bash out/make-diagnostic.sh >out/diagnostic-build.log 2>&1
run_vm observe 100 diagnostic.gz init=/labinit
if [[ $mode = all ]]; then
  bash out/make-display.sh >out/display-build.log 2>&1
  run_vm display 65 display.gz init=/labinit
  # graphics 只在虚拟机内调用 /etc/init.d/upgrade-server start，不发送升级包。
  bash out/make-graphics.sh >out/graphics-build.log 2>&1
  run_vm graphics 100 graphics.gz init=/labinit
fi
bash out/make-fallback.sh >out/fallback-build.log 2>&1
if [[ $mode = all ]]; then run_vm fallback 115 fallback.gz init=/labinit; fi
bash out/dom-video.sh >out/dom-video.log 2>&1
sha256sum /usr/share/ovmf/OVMF.fd >>out/environment.txt
run_vm efi 105 fallback.gz init=/labinit
bash out/make-control.sh >out/control-build.log 2>&1
run_vm control 80 control.gz init=/labinit
python out/collect.py >out/summary.txt
cat out/summary.txt
# verify-run.py 用于核验原次采集的证据，复现时不强制要求结果和原次相同。

