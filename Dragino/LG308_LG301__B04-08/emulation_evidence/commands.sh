#!/usr/bin/env bash
# 服务器端重放。运行示例见 README_run.md。无参数只重放探测和最终方案。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-08"
export B04_REPLAY="replay-$(date -u +%Y%m%dT%H%M%SZ)-$$"
source out/env.sh
case "${1:-final}" in final|all) ;; *) echo 'Usage: bash out/commands.sh [all|final]' >&2; exit 2;; esac
mkdir "$OUT"
echo "Results: $OUT"
bash out/process-check.sh >"$OUT/before.txt"
mkdir "$WORK" # Never reuse or remove an existing work tree.
cleanup_b0408() {
    if bash out/process-check.sh >"$OUT/pgrep.txt"; then
        rm -rf -- "$BASE/_work"
    else
        echo 'QEMU still present, retaining its work tree' >&2
        return 1
    fi
    sha256sum -c "$BASE/out/sample.sha256" >"$OUT/check-after.txt"
}
trap cleanup_b0408 EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
sha256sum -c out/sample.sha256
sha256sum -c out/inputs.sha256
sha256sum sample.fw >"$OUT/sample.sha256"
bash out/versions.sh
binwalk sample.fw >"$OUT/binwalk.txt"
rc=0
unsquashfs -processors 2 -no-progress -offset 1441792 -dest _work/rootfs sample.fw >"$OUT/extract.log" 2>&1 || rc=$?
if (( rc != 0 )); then
    # 普通账号在宿主机不能创建 /dev/console。只接受本样本已核对过的这一条诊断。
    [[ $rc == 2 ]] && grep -q 'dev/console.*superuser' "$OUT/extract.log" && grep -q 'created 2248 files' "$OUT/extract.log" || exit "$rc"
fi
bash out/layout.sh
bash out/check-files.sh
# first.sh 在 ~/IotAgentQemu 下用指定 Python 运行原工具，GET /，记录退出码和 stderr。
bash out/first.sh
bash out/process-check.sh > "$OUT/after-harness.txt"
run_b0408() {
    local mode=$1 label=$2 seconds=$3
    bash out/process-check.sh
    python out/mkinit.py "$mode" | tee "$OUT/mkinit-$mode.log"
    python out/runvm.py "$label" "$seconds"
    sha256sum _work/guest.cpio > "$OUT/$label/guest.sha256"
    bash out/process-check.sh > "$OUT/$label/pgrep.txt"
}
if [[ ${1:-final} == all ]]; then run_b0408 stock 01-stock 76; fi
bash out/modules.sh > "$OUT/modules.log" 2>&1
python out/netmodules.py >"$OUT/netmodules.log"
if [[ ${1:-final} == all ]]; then run_b0408 bridge 02-bridge 115; fi
bash out/add-crc.sh
if [[ ${1:-final} == all ]]; then run_b0408 full 03-full 108; fi
run_b0408 runtime 04-runtime 105
python out/collect.py 04-runtime
