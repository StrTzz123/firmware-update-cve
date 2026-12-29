#!/bin/bash
# 在 Tsinghua 执行 bash ~/lab_runs/B04-17/out/commands.sh
# 当前成功配方的复现入口。早期尝试在 attempt-*/ 内保留各自控制脚本与原始日志。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
cd ~/lab_runs/B04-17
top=$PWD
sha256sum -c out/sample.sha256
if pgrep -a qemu-system | grep -F 'B04-17-6000V'; then echo 'B04-17 VM already running' >&2; exit 1; fi
# 不覆盖已有工作树或之前的观测。
mkdir _work
dest=$(mktemp -d "$top/out/replay-$(date -u +%Y%m%dT%H%M%SZ)-XXXX")
echo "$dest"
finish() {
  rc=$?
  trap - EXIT
  cd "$top"
  pgrep -a qemu-system >"$dest/qemu.after.txt" || :
  if grep -Fq 'B04-17-6000V' "$dest/qemu.after.txt"; then
    echo 'VM is still present, preserving _work' >&2
    exit 1
  fi
  rm -rf -- "$top/_work"
  sha256sum -c out/sample.sha256 >"$dest/integrity.txt" || rc=1
  exit "$rc"
}
trap finish EXIT
mkdir -p _work/stage/_work/{home,tmp}
export TMPDIR=$top/_work/stage/_work/tmp XDG_CACHE_HOME=$top/_work/stage/_work/home
cp out/{unpack.py,prepare.sh,packages.py,make-base.sh,make-initrd.sh,init,guest.sh,lab-time,run-vm.py,verify.py} "$dest/"
sed -i "s/^file sample.fw$/file -L sample.fw/" "$dest/prepare.sh"
# 重定向探测工具的两个输出文件到本次记录目录。
sed 's|~/lab_runs/B04-17/out/|"$base"/out/|g' out/probe.sh >"$dest/probe.sh"
cd _work/stage
ln -s "$top/sample.fw" sample.fw
ln -s "$dest" out
pgrep -a qemu-system >out/qemu.before.txt || :
sha256sum sample.fw >out/sample.sha256
HOME=$XDG_CACHE_HOME 7z l sample.fw >out/7z-list.log 2>&1 || :
HOME=$XDG_CACHE_HOME binwalk sample.fw >out/binwalk.log 2>&1 || :
python out/unpack.py >out/payload.log 2>&1
bash out/prepare.sh
bash out/probe.sh
# 此样本在当前工具中应于启动任何 VM 之前返回 UnsupportedArch。
python -c 'import json; assert json.load(open("out/boot.json"))["outcome"]=="UnsupportedArch"'
python out/packages.py >out/packages.log 2>&1
bash out/make-base.sh >out/build.log 2>&1
bash out/make-initrd.sh
python out/run-vm.py kvm >out/run.log 2>&1
python out/verify.py >out/verify.log
cat out/verify.log
