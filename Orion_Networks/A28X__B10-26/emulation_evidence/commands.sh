#!/usr/bin/env bash
# 在 Tsinghua 上执行。用法见 README_run.md。复跑结果写入新的子目录。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-26"
B=$PWD
SRC=$B/out
PY=$HOME/.conda/envs/iotverify/bin/python
W=$B/_work
R=$W/ubi/1480733013/rootfs
mode=${1:-all}
case "$mode" in
   all|extract|sysv|noham|nodm|malta|web|webcli|webfs|webmac|stock) ;;
   *) echo '请选择 README_run.md 中的模式' >&2; exit 2;;
esac
sha256sum -c "$SRC/sample.sha256"
mkdir "$W"  # 已存在则退出，不清理其他运行的目录
O=$SRC/replay-$(date +%Y%m%d-%H%M%S)-$$
mkdir "$O"
export B W R O PY LC_ALL=C TMPDIR="$W" XDG_CACHE_HOME="$W/.cache" XDG_CONFIG_HOME="$W/.config" PYTHONDONTWRITEBYTECODE=1
finish_run() {
  cd "$B"
  sha256sum -c "$SRC/sample.sha256" >"$O/integrity.txt"
  (pgrep -a qemu-system || :) | awk '{print $1,$2}' >"$O/qemu_after.txt"
  (pgrep -a qemu-system || :) | grep -F -- '-name B10-26-' >"$O/own_after.txt" || :
  rm -rf -- "$W"
  printf 'Results in %s\n' "$O"
}
trap finish_run EXIT
(pgrep -a qemu-system || :) | awk '{print $1,$2}' >"$O/qemu_before.txt"
sha256sum sample.fw >"$O/sample.sha256"
cat emu_boot_probe.py > /dev/null
{ file sample.fw; cat "$O/sample.sha256"; 7z l sample.fw; } >"$O/layout.txt"
# 7z 16.02 自动展开 RPM 和内层 gzip，标准输出已经是 newc。
7z x -so sample.fw >"$W/main.cpio"
file "$W/main.cpio" >>"$O/layout.txt"
cpio -itv < "$W/main.cpio" >>"$O/layout.txt"
mkdir "$W/rpm"
(cd "$W/rpm"; cpio -idm --no-absolute-filenames < "$W/main.cpio"
 file *; cat components; grep -E '^CONFIG_.*(ENDIAN|MIPS|SQUASH|UBIFS|SMP|CPU_|SPI_|ARCH_|CAVIUM)' Config-*
 od -Ax -tx1z -N 96 rootfs.ubi) >>"$O/layout.txt"
ubireader_display_info _work/rpm/rootfs.ubi >> "$O/layout.txt"
ubireader_extract_files -o _work/ubi _work/rpm/rootfs.ubi >"$O/extract.log" 2>&1
(cd "$R"
 printf '\n## UBIFS extraction listing (before restoring modes, device nodes omitted)\n'
 find . -printf '%M %s %p -> %l\n' | sort
 printf '\n## Executables\n'
 for i in bin/busybox sbin/init sbin/httpd.elf sbin/ssa_process sbin/dm_app sbin/redis-server; do
    file "$i"; readelf -h "$i"; readelf -l "$i" | grep interpreter || :; readelf -d "$i" | grep NEEDED || :
 done; file sbin/web.upd) >>"$O/layout.txt"
rc=0
(cd "$HOME/IotAgentQemu" && "$PY" "$B/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json") >"$O/boot.log" 2>&1 || rc=$?
echo "$rc" >"$O/boot.exit"
if [ ! -e "$O/boot.json" ] && "$PY" -m json.tool "$O/boot.log" >/dev/null; then
    cp "$O/boot.log" "$O/boot.json"
fi
cat "$O/boot.log"
ubireader_display_info _work/rpm/kernel.ubi >"$O/kernel_ubi.txt"
ubireader_extract_files -o _work/boot _work/rpm/kernel.ubi >>"$O/kernel_ubi.txt" 2>&1
find _work/boot -maxdepth 4 -printf '%y %s %p\n' >>"$O/kernel_ubi.txt"
cp "$SRC"/guest-*.sh "$O/"
"$PY" "$SRC/mkram.py"
bash "$SRC/layout-extra.sh"
run_profile() {
   local label=$1 mode_name=$2 timeout_s=$3
   if [[ $mode != all && $mode != "$label" ]]; then return 0; fi
   mkdir "$O/$label"
   cp "$SRC/$label"/guest-*.sh "$O/"
   cp "$O"/guest-*.sh "$O/$label/"
   local include=0
   if [[ $label == webfs || $label == webmac ]]; then include=1; fi
   USE_BOOT_TREE="$include" "$PY" "$SRC/mkram.py"
   cp "$O/ubifs_manifest.txt" "$O/$label/"
   "$PY" "$SRC/runvm.py" "$label" "$mode_name" "$timeout_s"
}
run_profile sysv init 81
run_profile noham noham 102
run_profile nodm nodm 172
run_profile malta malta 172
run_profile web web 104
run_profile webcli webcli 107
run_profile webfs webfs 110
run_profile webmac webmac 106
if [[ $mode == all || $mode == stock ]]; then
   cp "$SRC/webmac"/guest-*.sh "$O/"
   USE_BOOT_TREE=1 "$PY" "$SRC/mkram.py"
   bash "$SRC/try-stock.sh"
fi
"$PY" "$SRC/index.py" "$O"
