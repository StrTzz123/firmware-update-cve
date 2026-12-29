#!/usr/bin/env bash
# 登录后从远程执行  bash ~/lab_runs/B13-02/out/commands.sh
# --rebuild 会在 _work 内下载公开的编译依赖、重建 ARM 内核。
# 默认从保存的原始样本、已缓存的内核和 BusyBox 包重建来宾。日志另存，保留上一次证据。
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B13-02"
B=$PWD
P=$HOME/.conda/envs/iotverify/bin/python
umask 022
mode=${1:---cached}
case "$mode" in --rebuild|--cached) ;; *) echo 'usage: bash out/commands.sh [--cached|--rebuild]' >&2; exit 2;; esac
head -2 out/inputs.sha256 | sha256sum -c -
mkdir _work  # 拒绝覆盖已有工作目录
export TMPDIR="$B/_work/tmp" XDG_CACHE_HOME="$B/_work/cache" XDG_CONFIG_HOME="$B/_work/config" PYTHONDONTWRITEBYTECODE=1
export O="$B/out/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir "$O" "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
echo "Logs in $O"
cleanup(){
  cd "$B"
  if [ -s _work/qemu.pid ]; then
    local vm
    vm=$(cat _work/qemu.pid)
    if [[ "$vm" =~ ^[0-9]+$ ]] && grep -aFq "$B/_work/ramfs.gz" "/proc/$vm/cmdline" 2>/dev/null &&
       grep -aFq "$B/_work/qemu.pid" "/proc/$vm/cmdline" && [ "$(cat "/proc/$vm/comm")" = qemu-system-arm ]; then
      kill -TERM "$vm" || :
      for i in {1..20}; do if [ ! -e "/proc/$vm" ]; then break; fi; sleep .25; done
    fi
  fi
  pgrep -a qemu-system | grep -F "$B/_work/" > "$O/qemu-after.txt" || :
  if [ -s "$O/qemu-after.txt" ]; then echo 'VM still running, check qemu-after.txt' >&2; return 1; fi
  rm -rf -- "$B/_work"
  head -2 out/inputs.sha256 | sha256sum -c - > "$O/verified.txt"
  echo 'No remaining lab QEMU. Removed _work.' >> "$O/verified.txt"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
bash out/extract.sh
cat "$O/boot.log"
if [ "$mode" = --rebuild ]; then
  bash out/prepare.sh > "$O/prepare.log" 2>&1
  bash out/build.sh > "$O/build.log" 2>&1
  cp _work/kernel.config "$O/"
  bash out/board.sh > "$O/board-build.log" 2>&1
else
  (cd out/runtime && sha256sum -c SHA256SUMS)
  dpkg-deb -x out/runtime/busybox.deb _work/bb
  mkdir -p _work/linux-6.6.166/arch/arm/boot
  cp out/runtime/zImage _work/linux-6.6.166/arch/arm/boot/zImage
fi
bash out/serial.sh > "$O/serial-build.log" 2>&1
bash out/pack.sh > "$O/pack.log" 2>&1
sha256sum _work/linux-6.6.166/arch/arm/boot/zImage _work/ramfs.gz _work/serial > "$O/images.sha256"
"$P" out/run_vm.py virt vm 75 > "$O/runner.log" 2>&1
grep -a -E 'e-RIC server started|Entering runlevel' "$O/vm/console.log" || :
grep -a -E '^(HTTP/|Server:|Location:)' "$O"/vm/curl-*-80.raw || :
grep -a -E '^curl: ' "$O"/vm/curl-*-443.stderr || :
