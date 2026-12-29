#!/usr/bin/env bash
# 在 Tsinghua 登录后运行 bash ~/lab_runs/B03-20/out/commands.sh
# 复现本次无密码的解包尝试。unzip 失败时保留其退出码。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B03-20"
base=$PWD
work=$base/_work
out=$base/out
py=$HOME/.conda/envs/iotverify/bin/python
[[ -f sample.fw && -d out && ! -L out ]] || exit 1
mkdir "$work"  # 如果已有工作目录则停止，保留其中内容
export TMPDIR="$work/tmp" XDG_CACHE_HOME="$work/cache" XDG_CONFIG_HOME="$work/config"
export PYTHONDONTWRITEBYTECODE=1
qemu_check() {
    date -u '+%FT%TZ'
    # 共享主机只保留本项目的命令行，其他任务仅计数。
    (pgrep -a qemu-system || :) | awk -v root="$base/" '
      index($0,root){print; n++}
      END {printf "QEMU processes mentioning project path = %d, others = %d\n",n,NR-n}'
}
finish() {
    rc=$?
    trap - EXIT
    rm -rf -- "$work"
    {
        date -u '+%FT%TZ'
        echo "exit_code=$rc"
        if [[ ! -e "$work" ]]; then echo "_work removed"; fi
        sha256sum -c "$out/sample.sha256"
        qemu_check
    } > "$out/cleanup.txt"
    exit "$rc"
}
trap finish EXIT
mkdir "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$work/home"
sha256sum sample.fw > "$out/sample.sha256"
{
    date -u '+%FT%TZ'
    hostname
    pwd -P
    uname -sm
    sha256sum emu_boot_probe.py
    "$py" --version
    for binary in binwalk 7z unzip unsquashfs file readelf cpio ss curl; do
        command -v "$binary" || echo "missing $binary"
    done
    for arch in arm aarch64 mipsel mips riscv64; do
        qemu=qemu-system-$arch
        if command -v "$qemu"; then "$qemu" --version | head -n 1; fi
    done
    (
        cd "$HOME/IotAgentQemu"
        "$py" - <<'PY'
from experiments.mvp_guardrailed_harness.env_paths import (
    resolve_kernel_mipsel, resolve_kernel_mipseb, resolve_arm_virt_kernel)
for resolver in (resolve_kernel_mipsel, resolve_kernel_mipseb, resolve_arm_virt_kernel):
    p = resolver()
    print(resolver.__name__, p, 'is_file=', p.is_file())
PY
    )
    qemu_check
} > "$out/environment.txt" 2>&1
(
    cd "$HOME/IotAgentQemu"
    "$py" "$base/emu_boot_probe.py" --help
) > "$out/probe-help.txt" 2>&1
HOME="$work/home" binwalk sample.fw > "$out/binwalk.txt" 2>&1
{
    file sample.fw
    stat -c '%n %s bytes' sample.fw
    cat "$out/sample.sha256"
    cat "$out/binwalk.txt"
    HOME="$work/home" 7z l -slt -- sample.fw
    unzip -Z -v sample.fw
} > "$out/layout.txt" 2>&1
rc=0
HOME="$work/home" unzip -n sample.fw -d _work </dev/null > "$out/unpack.log" 2>&1 || rc=$?
{
    printf '\nunzip exit code = %s\n' "$rc"
    cat "$out/unpack.log"
    if ((rc)) && [[ ! -s "$work/firmware.tar" ]]; then
        echo '未取得 firmware.tar，内层文件列表、主程序 file / readelf -h 及 CPU 架构均不可用。'
    fi
} >> "$out/layout.txt"
"$py" - "$rc" <<'PY'
from pathlib import Path
import json, sys, zipfile
with zipfile.ZipFile('sample.fw') as z:
    member = z.getinfo('firmware.tar')
status = dict(stage='unpack', unzip_exit=int(sys.argv[1]), member=member.filename,
              encrypted=bool(member.flag_bits & 1), expected_size=member.file_size,
              extracted=Path('_work/firmware.tar').is_file(), arch=None,
              boot_probe_executed=False, vm_started=False, outcome=None,
              host_port=None, http_attempted=False)
Path('out/run.json').write_text(json.dumps(status, indent=2)+'\n')
PY
cat "$out/unpack.log"
exit "$rc"
