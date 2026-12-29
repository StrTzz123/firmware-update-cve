#!/usr/bin/env bash
# 远端重放主流程。首次实跑命令和各次原始 QEMU 参数见 first.sh 与每个子目录的 qemu.cmd。
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-26/out/commands.sh'
set -euo pipefail
umask 077
ulimit -c 0
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B05-26
B=$PWD
PY="$HOME/.conda/envs/iotverify/bin/python"
echo '42fe457d60e630741ce0a61e66fd08750799bb6079f15e3f5f00129cb076d5a8  sample.fw' | sha256sum -c -
# Put replay output in a fresh directory. Never remove an existing work tree.
R=$(mktemp -d "$B/out/replay-XXXXXXXX")
mkdir "$B/_work"
trap 'cd "$B"; rm -rf -- "$B/_work"' EXIT
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$B/_work/tmp" XDG_CACHE_HOME="$B/_work/cache" XDG_CONFIG_HOME="$B/_work/config" XDG_DATA_HOME="$B/_work/data"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
echo "本次输出 $R"
cp out/{unpack.py,addresses.py,layout.sh,resources.py,boot_arm.py,build_mdio.sh,mdio.c,tick.h,release.h,twsi.h,usb.h,mdio.h,rom.S,gather.sh} "$R/"
# Run from a disposable child so relative out/ paths cannot overwrite the original evidence.
cd "$B/_work"
mkdir _work
ln -s "$R" out
ln -s "$B/sample.fw" sample.fw
HOME="$PWD" binwalk "$B/sample.fw" >out/binwalk.txt
"$PY" out/unpack.py >out/unpack.log
bash out/layout.sh
"$PY" out/addresses.py >out/bases.txt
"$PY" out/resources.py >out/resources.txt
cat out/bases.txt out/resources.txt >>out/layout.txt
qemu-system-arm -machine help >out/arm-machines.txt
(
 cd ~/IotAgentQemu
 rc=0
 "$PY" "$B/emu_boot_probe.py" --rootfs "$B/_work/_work/rootfs" --probe "GET /" --json "$R/boot.json" >"$R/boot.log" 2>&1 || rc=$?
 echo "$rc" >"$R/boot.exit"
 # UnsupportedArch exits before writing --json, so retain the exact JSON from stdout.
 if [[ ! -s "$R/boot.json" ]]; then
   "$PY" -m json.tool "$R/boot.log" >/dev/null
   cp "$R/boot.log" "$R/boot.json"
 fi
)
bash out/build_mdio.sh
# Single VM, QMP on a private Unix socket, no host mount. GET / only after matching the QEMU PID via ss.
"$PY" out/boot_arm.py >out/net-run.log 2>&1
bash out/gather.sh
pgrep -a qemu-system | awk -v b="$B/" 'index($0,b) || index($0,"B05-26-")' >out/pgrep-matches.txt || true
test ! -s out/pgrep-matches.txt
(cd "$B"; sha256sum sample.fw) >out/sample.after.sha256
cat out/run.json
