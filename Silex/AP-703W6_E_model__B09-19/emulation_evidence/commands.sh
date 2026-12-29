#!/usr/bin/env bash
# 在客户端执行 ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-19/out/commands.sh'
# 默认只复现最终轮。传入 all 可依次复现五轮，原始日志不覆盖。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-19"
base=$PWD
test -f sample.fw
sha256sum -c out/sample.sha256
case "${1:-wired}" in
  all) stages=(pass1 pass2 pass3 pass4 pass5) ;;
  wired) stages=(pass5) ;;
  *) echo "usage: bash out/commands.sh [wired|all]" >&2; exit 2 ;;
esac
# 不删除先前任务的目录。下列 mkdir 也阻止同一任务并发重跑。
mkdir _work
run=$(mktemp -d "$base/out/replay-XXXXXXXX")
echo "Writing $run"
cleanup(){
  cd "$base"
  if pgrep -a qemu-system | grep -F -- '-name B09-19-compat ' | grep -F "$base/_work/" >"$run/remaining.txt"; then
    echo "VM still present; retained _work" >&2
    return 1
  fi
  rm -rf -- "$base/_work"
  sha256sum -c out/sample.sha256 | tee "$run/sample-after.txt"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
export TMPDIR="$base/_work/tmp" XDG_CACHE_HOME="$base/_work/cache" PYTHONDONTWRITEBYTECODE=1
export GOCACHE="$base/_work/cache/gobuild" GOTMPDIR="$TMPDIR"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
cd "$base/_work"
mkdir _work
ln -s "$run" out
ln -s "$base/sample.fw" sample.fw
cp "$base"/out/{*.py,*.sh,guest-init*,guest-watch*,board-*} "$run/"
bash out/versions.sh >out/versions.txt
sha256sum "$base/emu_boot_probe.py" >>out/versions.txt
sha256sum sample.fw >out/sample.sha256
probe="$base/emu_boot_probe.py"
py="$HOME/.conda/envs/iotverify/bin/python"
(cd "$HOME/IotAgentQemu"; "$py" "$probe" --help) >out/probe-help.txt 2>&1
7z l sample.fw >out/archive.txt
7z x -o_work sample.fw >out/extract.log 2>&1
fw=_work/ap703w6_em_2_2_0/AP-703W6_Em.bin
HOME=$PWD/_work binwalk "$fw" >out/binwalk.txt 2>&1
python out/unpack_vup.py "$fw" >out/records.log
for f in _work/part-00800000.bin _work/part-03c00000.bin; do
  ubireader_display_info "$f" >>out/ubi.txt 2>&1
  ubireader_extract_images -o _work/ubi "$f" >>out/extract.log 2>&1
done
unsquash(){
  local code=0
  unsquashfs -processors 3 -no-progress -d "_work/$1" "$2" >>out/extract.log 2>&1 || code=$?
  echo "$1 exit=$code" >>out/extract.log
  if ((code!=0)); then
    [[ "$1" != wifi && "$code" = 2 ]] && grep -q "device _work/$1/dev/console" out/extract.log || return "$code"
  fi
}
unsquash rootfs _work/ubi/*/*-ubi_rootfs.ubifs
unsquash wifi _work/ubi/*/*-wifi_fw.ubifs
bash out/layout.sh >out/layout.txt 2>&1
bash out/inspect.sh >>out/layout.txt
rootfs=$PWD/_work/rootfs
rc=0
(cd "$HOME/IotAgentQemu"; "$py" "$probe" --rootfs "$rootfs" --probe "GET /" --json "$run/boot.json") >out/boot.log 2>&1 || rc=$?
echo "$rc" >out/boot.exit
# 本样本走 UnsupportedArch 分支，原程序仅打印 JSON，不写 --json。
if [[ ! -s out/boot.json ]] && python -m json.tool out/boot.log >/dev/null 2>&1; then cp out/boot.log out/boot.json; fi
cat out/boot.log
(umask 000; unsquash system _work/ubi/*/*-ubi_rootfs.ubifs)
bash out/get-kernel.sh >out/kernel.log 2>&1
cp _work/debian/current.sha256 out/debian.sha256
cmp "$base/out/debian.sha256" out/debian.sha256 || echo 'Debian current changed, see debian.sha256'
for stage in "${stages[@]}"; do
  # 早期轮次按当时的采集脚本、模块和设备参数重放
  case "$stage" in
    pass1) init=guest-init.pass1; watch=guest-watch.pass1; pack=mkinitrd.pass3.sh; vm=run-vm.pass4.py ;;
    pass2|pass3) init=guest-init.pass4; watch=guest-watch.pass3; pack=mkinitrd.pass3.sh; vm=run-vm.pass4.py ;;
    pass4) init=guest-init.pass4; watch=guest-watch.pass4; pack=mkinitrd.pass4.sh; vm=run-vm.pass4.py ;;
    pass5) init=guest-init; watch=guest-watch; pack=mkinitrd.sh; vm=run-vm.py ;;
  esac
  cp "$base/out/$init" out/guest-init
  cp "$base/out/$watch" out/guest-watch
  cp "$base/out/$pack" out/mkinitrd.sh
  cp "$base/out/$vm" out/run-vm.py
  bash out/one.sh "$stage"
done
python out/collect.py pass5
python out/validate.py | tee out/validation.txt
