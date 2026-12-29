#!/usr/bin/env bash
# 从本机重放
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-03/out/commands.sh'
# 所有子脚本均保存在服务器 out/。重放日志放入新目录，不覆盖本次测量。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B08-03
export BASE="$PWD" KDIR="$HOME/datasets/kernels/arm_virt"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$BASE/_work/tmp" XDG_CACHE_HOME="$BASE/_work/cache"
export XDG_CONFIG_HOME="$BASE/_work/config" XDG_RUNTIME_DIR="$BASE/_work/run" HISTFILE=/dev/null
export ROOT="$BASE/_work/fs/1702123468/ubifs"
export OUT="$BASE/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
test ! -L _work && test ! -e _work || { echo '_work already exists' >&2; exit 2; }
mkdir _work
mkdir "$OUT"
echo "$OUT"
# 只记录共享主机其余虚拟机的 PID 和程序名。
inventory() { { pgrep -a qemu-system || :; } | cut -d' ' -f1,2; }
check_idle() {
    if { pgrep -a qemu-system || :; } | grep -F "$BASE/_work/" >"$OUT/qemu.owned"; then
        echo 'This workspace still has a live QEMU process.' >&2
        return 1
    fi
}
cleanup() {
    cd "$BASE"
    inventory >"$OUT/qemu.after"
    check_idle || return 1
    rm -rf -- "$BASE/_work"
    test ! -e "$BASE/_work"
    sha256sum -c "$OUT/sample.sha256" >"$OUT/sample.check"
}
trap cleanup EXIT
mkdir -p _work/{tmp,cache,config,run}
inventory >"$OUT/qemu.before"
check_idle
sha256sum -c out/sample.sha256
sha256sum sample.fw >"$OUT/sample.sha256"
sha256sum emu_boot_probe.py "$KDIR/vmlinuz-6.1.0-50-armmp" >"$OUT/inputs.sha256"
sed -n '1,125p' emu_boot_probe.py
HOME="$BASE/_work" binwalk sample.fw >"$OUT/binwalk.txt" 2>&1
dd if=sample.fw of=_work/root.ubi bs=1M skip=6 status=none
ubireader_display_info _work/root.ubi >"$OUT/ubi.txt" 2>&1
# 首次默认提取没有保留执行位，第二次按 inode 恢复权限。
ubireader_extract_files -o _work/unpacked _work/root.ubi >"$OUT/extract.log" 2>&1
python out/extract_modes.py >"$OUT/modes.log" 2>&1
test -x "$ROOT/bin/busybox" && test -x "$ROOT/usr/sbin/lighttpd"
bash out/layout.sh
# probe.sh 在 ~/IotAgentQemu 中运行原工具。首次实测的 OUT 是 $BASE/out。
bash out/probe.sh
check_idle
bash out/pack-root.sh >"$OUT/pack.log" 2>&1
run_one() {
    check_idle
    bash out/pack-extra.sh "$1" >"$OUT/pack-$1.log" 2>&1
    python out/launch.py "$1" "$2" >"$OUT/$1-run.log" 2>&1
    check_idle
}
run_one stock 85
run_one full 180
for log in console.log guest.log probes.txt netstat.txt; do
    if [ -f "$OUT/full/$log" ]; then cp "$OUT/full/$log" "$OUT/$log"; fi
done

if [ -f "$OUT/full/ui.txt" ]; then cat "$OUT/full/ui.txt" >> "$OUT/probes.txt"; fi
python out/summarize.py
