#!/bin/bash
# 在 Tsinghua 运行。原始观测保留在 out/，--replay 将日志写到独立目录。
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-03/out/commands.sh --replay'
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
umask 077
cd "$HOME/lab_runs/B05-03"
unset B05_REPLAY
origin=$PWD
case "${1:---check}" in
  --check)
    sha256sum -c out/sample.sha256
    if [ -f out/manifest.sha256 ]; then (cd out && sha256sum --quiet -c manifest.sha256); fi
    cmp out/console.log out/plus/console.log
    cmp out/netstat.txt out/plus/netstat.txt
    cmp out/probes.txt out/plus/probes.txt
    "$HOME/.conda/envs/iotverify/bin/python" - <<'PY'
import json,hashlib
from pathlib import Path
p=Path("out")
b=json.loads((p/"boot.json").read_text())
assert b==json.loads((p/'boot.log').read_text())
print(b['outcome'],b['host_port'],b['readiness']['reason'])
s=json.loads((p/"state.json").read_text())
assert s["observations"]==5 and s["returncode"]==0
a=json.loads((p/"integrity.json").read_text())
assert len(a)==7 and len({i['uri'] for i in a})==6
for i in a:
    body=(p/"plus"/i['response']).read_bytes().split(b'\r\n\r\n',1)[1]
    assert i["identical"] and hashlib.sha256(body).hexdigest()==i["original_sha256"]
print('Verified all 7 saved HTTP 200 responses.')
PY
    test ! -e _work
    exit 0 ;;
  --replay) ;;
  *) echo "usage: $0 [--check|--replay]" >&2; exit 2 ;;
esac
exec 9<out/commands.sh
flock -n 9
if pgrep -a qemu-system | grep -F -e "$origin/" -e 'B05-03-' >/dev/null; then echo 'B05-03 VM already running'; exit 1; fi
sha256sum -c out/sample.sha256
run=$(mktemp -d "$origin/out/run.XXXXXX")
export B05_REPLAY=${run##*/}
mkdir -p "$run/out"
ln -s "$origin/sample.fw" "$run/sample.fw"
ln -s "$origin/emu_boot_probe.py" "$run/emu_boot_probe.py"
cp out/{sample.sha256,0*.sh,env.sh,helper-record.sh,cleanup.sh,*.py,preinit,observe,observe-plus,static.conf} "$run/out/"
. "$origin/out/env.sh"
echo "$O"
trap 'bash "$origin/out/cleanup.sh"' EXIT
(pgrep -a qemu-system || true) | awk '{print $1,$2}' >out/qemu-before.txt
# 01 和 02 按 upgrade.xml 分区切分，提取内核中的 newc 以及 UBIFS，生成布局与 ELF 信息。
bash out/01-unpack.sh
bash out/02-layout.sh
# 03 在 ~/IotAgentQemu 运行给定脚本。旁路采样只读该实例的回环 HTTP 端口。
bash out/03-probe.sh &
helper=$!
bash out/helper-record.sh "$helper" &
monitor=$!
wait "$helper"
wait "$monitor" || true
bash out/04-inspect.sh
# 厂商 Image 和只调整 uImage 装载位置的第二轮。后面的各轮使用 ARM virt 兼容内核。
"$PY" out/vendor.py
"$PY" out/vendor.py --aligned
bash out/05-pack.sh
"$PY" out/runvm.py stock >out/stock-run.log 2>&1
bash out/06-ramapp.sh
"$PY" out/runvm.py ramapp >out/ramapp-run.log 2>&1
bash out/07-plus.sh
"$PY" out/runvm.py plus >out/plus-run.log 2>&1
bash out/08-save.sh
cat out/validation.txt
