#!/usr/bin/env bash
# 从工作站执行 ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-18/out/commands.sh'
# 这是复跑入口。原运行的 QEMU 和 curl 命令分别在各子目录的 results.json 与 probes.txt。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B05-18"
BASE=$PWD
PY=$HOME/.conda/envs/iotverify/bin/python
export PYTHONDONTWRITEBYTECODE=1
exec 9<"$BASE/out/commands.sh"
flock -n 9 || { echo '复跑已在进行中' >&2; exit 1; }
if pgrep -a qemu-system | grep -F ' -name B05-18-'; then
    echo '已有本任务 VM，退出。' >&2
    exit 1
fi
sha256sum -c out/sample.sha256
RUN=$(mktemp -d "$BASE/out/replay-XXXXXXXX")
echo "复跑输出 $RUN/out"
cd "$RUN"
mkdir -p out _work/tmp
export TMPDIR="$RUN/_work/tmp" XDG_CACHE_HOME="$RUN/_work/cache" XDG_CONFIG_HOME="$RUN/_work/config" XDG_DATA_HOME="$RUN/_work/share"
finish() {
    rc=$?
    trap - EXIT
    cd "$RUN"
    rm -rf -- "$RUN/_work"
    date -u -Is >out/cleanup.txt
    sha256sum -c out/sample.sha256 >>out/cleanup.txt || rc=1
    if pgrep -a qemu-system | grep -F ' -name B05-18-' >>out/cleanup.txt; then
        rc=1
    else
        echo 'No B05-18 QEMU process' >>out/cleanup.txt
    fi
    exit "$rc"
}
trap finish EXIT
ln -s "$BASE/sample.fw" sample.fw
ln -s "$BASE/emu_boot_probe.py" emu_boot_probe.py
cp "$BASE"/out/{layout.sh,build.sh,guest-init.sh,launch.py,deps.sh,check_static.py,packages.urls,packages.sha256,sample.sha256} out/
unzip -n sample.fw -d _work/dist >out/unzip.log
pkg=(_work/dist/*/update.pkg)
HOME="$RUN/_work" binwalk "${pkg[0]}" >out/binwalk.log
unzip -n "${pkg[0]}" -d _work/rootfs >out/unzip-pkg.log
ipc=_work/rootfs/mnt/mtd/ipc
for z in ipc_server onvif; do
    unzip -n "$ipc/$z" -d "$ipc/tmpfs/" >>out/unzip-nested.log
done
bash out/layout.sh
rc=0
(
    cd "$HOME/IotAgentQemu"
    "$PY" "$BASE/emu_boot_probe.py" --rootfs "$RUN/_work/rootfs" --probe "GET /" --json "$RUN/out/boot.json" >"$RUN/out/boot.log" 2>&1
) || rc=$?
echo "$rc" >out/boot.exit
if [ ! -s out/boot.json ] && "$PY" -m json.tool out/boot.log >/dev/null 2>&1; then
    cp out/boot.log out/boot.json
fi
if [ "${1:-}" = layout ]; then exit 0; fi
bash out/deps.sh >out/deps.log 2>&1
bash out/build.sh >out/build.log 2>&1
if [ "$#" = 0 ]; then set -- direct vendor compat media static paths sdk sensor autoconf; fi
for mode in "$@"; do
    case "$mode" in direct|vendor|compat|media|static|paths|sdk|sensor|autoconf) ;; *) exit 2;; esac
    "$PY" out/launch.py "$mode"
    "$PY" - "$mode" <<'PY'
import json,sys
from pathlib import Path
p=Path('out')/sys.argv[1]
r=json.loads((p/'results.json').read_text())
if r.get('exit')!=0 or not r.get('probes') or b'Power down' not in (p/'console.log').read_bytes():
    raise SystemExit('Check '+str(p))
PY
    if [ "$mode" = static ]; then "$PY" out/check_static.py >out/static/check.txt; fi
    if [ "$mode" = compat ]; then cp out/compat/{console.log,netstat.txt,probes.txt} out/; fi
done
