#!/usr/bin/env bash
# 远程复现主实验。运行位置 Tsinghua，默认新建 out/replay-*/ 保留原始证据。
# 从工作站启动的命令
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B12-22/out/commands.sh'
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B12-22
export B=$HOME/lab_runs/B12-22
export W=$B/_work O=$B/out P=$HOME/.conda/envs/iotverify/bin/python H=$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$W TMP=$W TEMP=$W XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_RUNTIME_DIR=$W/run PYTHONNOUSERSITE=1
umask 077
ulimit -c 0
export S="$B/out"
case "${1:-run}" in run|--prepare-only) ;; *) exit 2;; esac
test -f "$S/boot_mips.py" && test -f "$B/sample.fw"
mkdir -m 700 "$W" # 原目录存在则中止，避免覆盖其它运行
export O="$S/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$O" "$W"/{cache,config,run}
trap 'bash "$S/finish.sh"' EXIT
printf 'output %s\n' "$O"
# 每个复现目录中包含使用的脚本版本
cp "$S"/*.py "$S"/*.S "$S"/*.inc "$S"/*.sh "$O/"
pgrep -a qemu-system >"$O/qemu.before.txt" || test "$?" -eq 1
sha256sum sample.fw > "$O/sample.sha256"
sha256sum -c "$S/sample.sha256"
{
 date -Is
 uname -srm
 file sample.fw
 "$P" -V
 "$P" -c 'import capstone; print("capstone",capstone.__version__)'
 qemu-system-mips --version
 qemu-system-mips -machine help
 qemu-system-mips -cpu help
 clang --version
 command -v binwalk readelf qemu-system-mips llvm-objcopy curl ss
 sha256sum emu_boot_probe.py
} >"$O/environment.txt" 2>&1
binwalk sample.fw >"$O/binwalk.txt" 2>&1
"$P" "$S/unpack.py" >"$O/layout.txt" 2>&1
(cd ~/IotAgentQemu && "$P" "$B/emu_boot_probe.py" --help) >"$O/probe-help.txt" 2>&1
# 先执行用户提供的探针。UnsupportedArch 早退时原样复制 stdout JSON。
(
 cd ~/IotAgentQemu
 rc=0
 ~/.conda/envs/iotverify/bin/python ~/lab_runs/B12-22/emu_boot_probe.py --rootfs "$W/rootfs" \
    --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1 || rc=$?
 echo "$rc" >"$O/boot.rc"
 if [ ! -s "$O/boot.json" ]; then
    "$P" -c 'import json,sys;json.load(open(sys.argv[1]))' "$O/boot.log" && cp "$O/boot.log" "$O/boot.json"
 fi
)
bash "$S/rom.sh" refill
bash "$S/rom.sh" mask -DMASK_MALTA_PIC
printf '\000\000\000\002' >"$W/status.be"
"$P" "$S/mmio.py" >"$O/mmio.txt"
"$P" "$S/diagnostic.py" >"$O/diagnostic.txt"
"$P" "$S/spi.py" >"$O/spi.txt"
clang -target mips-linux-gnu -march=mips32 -EB -c "$S/flashread.S" -o "$W/read.o"
llvm-objcopy --only-section=.text -O binary "$W/read.o" "$W/read.bin"
"$P" "$S/flash.py" >"$O/flash.txt"
"$P" "$S/extended.py" >"$O/extended.txt"
sha256sum -c "$S/work-images.sha256" >"$O/build-check.txt"
if [ "${1:-}" = '--prepare-only' ]; then
  echo 'No manual VM launched.'
  exit 0
fi
# 每次使用 QMP stdio 启停一台 VM，记录命令、寄存器、串口、QEMU 跟踪和 ss。
# 启动实验中的其余探索性分支（包括启动失败者）逐条命令见原始 out/*/command.txt。
# 不自动复现 -M none 的异常退出或无效 PCI 配置。
run_mips() {
    local label=$1
    shift
    "$P" "$S/boot_mips.py" "$label" 24Kf "$@" >"$O/${label}_run.log" 2>&1
}
trace=in_asm,unimp,guest_errors,invalid_mem
seed="-device loader,file=$W/status.be,addr=0x01ffc008,force-raw=on"
masked="-bios $W/mask.bin $seed"
flash="$masked -device loader,file=$W/read.bin,addr=0x1900000,force-raw=on -device loader,file=$W/nor.bin,addr=0x1000000,force-raw=on"
run_mips malta-24Kf
run_mips map-only --extra="-bios $W/refill.bin"
run_mips status-be --extra="-bios $W/refill.bin $seed"
run_mips pic-mask --late --trace "$trace" --secs 5 --extra="$masked"
run_mips io-watch --late --observe --trace "$trace" --secs 30 --image mmio.bin --extra="$masked"
run_mips tty-watch --late --observe --trace "$trace" --secs 9 --image diagnostic.bin --extra="$masked"
run_mips spi-watch --late --observe --trace "$trace" --secs 12 --image spi.bin --extra="$masked"
run_mips flash-watch --late --observe --trace "$trace" --secs 18 --image flash-test.bin --extra="$flash"
# 最后一步会在 ss 核实本次 QEMU PID 后只对动态回环转发端口执行 curl GET /。
bash "$S/long.sh" extended 90 extended.bin nor.bin
bash "$S/collect.sh"
