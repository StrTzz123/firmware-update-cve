#!/bin/bash
# 远端复现入口。用法为 bash out/commands.sh [compat|oem|baseline|all]。
# 初次实测按 native、compat、baseline、oem 顺序串行运行，原始命令在各目录 qemu.cmd 和 probes.txt。
# native 的旧版 netstat -p 无效，重跑基线选用 baseline 的修正版。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-19"
lab=$PWD
case "${1:-compat}" in
    all) modes=(baseline compat oem) ;;
    baseline|compat|oem) modes=("${1:-compat}") ;;
    '') modes=(compat) ;;
    *) echo 'Use compat, oem, baseline or all' >&2; exit 2 ;;
esac
sha256sum -c out/sample.sha256
mkdir "$lab/_work" # 仅清理本次新建的工作区，已有目录时立即退出
saved="$lab/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
finish_replay() {
    rc=$?
    trap - EXIT
    cd "$lab"
    if [ -d "$lab/_work/out" ]; then
        mv "$lab/_work/out" "$saved" || exit 1
        (pgrep -a qemu-system || true) | awk -v lab="$lab/" 'index($0,lab){print}' >"$saved/qemu_after.txt"
        sha256sum -c out/sample.sha256 >"$saved/sample_check.txt" || rc=1
        echo "$saved"
    fi
    rm -rf -- "$lab/_work"
    exit "$rc"
}
trap finish_replay EXIT
mkdir "$lab/_work/out"
cp sample.fw "$lab/_work/"
cp out/{unpack.sh,layout.sh,parts.py,probe.sh,build.sh,vm.py,verify.py,sample.sha256} "$lab/_work/out/"
export B08_REPLAY=1
source "$lab/out/environment.sh"
# unpack.sh 调用 binwalk、unsquashfs 和 layout.sh，后者按 TAPR 边界解出 JFFS2 并记录 file 和 readelf。
bash out/unpack.sh
# 原始运行在 ~/IotAgentQemu 中执行以下命令，复现时仅把数据路径重定向到独立工作区。
# ~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-19/emu_boot_probe.py --rootfs ~/lab_runs/B08-19/_work/rootfs --probe "GET /" --json ~/lab_runs/B08-19/out/boot.json > ~/lab_runs/B08-19/out/boot.log 2>&1
bash out/probe.sh
cat out/boot.log
for mode in "${modes[@]}"; do
    cp "$lab/out/$mode"/guest-{init,observe}.sh out/
    bash out/build.sh "$mode"
    python out/vm.py "$mode"
    python out/verify.py "$mode"
    cat "out/$mode/verification.txt"
done
