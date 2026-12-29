#!/usr/bin/env bash
# On Tsinghua. Run using bash ~/lab_runs/B07-24/out/commands.sh
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B07-24"
# A replay has its own out/ and _work/. Keep the recorded evidence intact.
case "${1:-}" in ''|--all) ;; *) echo "Usage: bash out/commands.sh [--all]" >&2; exit 2;; esac
umask 077
ROOT=$PWD
exec 9<"$ROOT/out/commands.sh"
flock -n 9 || { echo "Another replay is running" >&2; exit 1; }
D=$(mktemp -d "$ROOT/out/replay-XXXXXXXX")
mkdir "$D/out" "$D/out/trials"
cp "$ROOT"/out/*.{c,py} "$ROOT/out/build.sh" "$ROOT/out/collect.sh" "$D/out/"
ln -s "$ROOT/sample.fw" "$D/sample.fw"
ln -s "$ROOT/emu_boot_probe.py" "$D/emu_boot_probe.py"
cd "$D"
echo "Output: $D/out"
O=$D/out
W=$D/_work
mkdir "$W"
cleanup_run() {
  pgrep -a qemu-system > "$O/qemu.after.txt" || :
  if grep -Fq "$W/" "$O/qemu.after.txt"; then
     echo "Check VM cleanup in $O/qemu.after.txt" >&2
     return 1
  fi
  rm -rf -- "$W"
  test ! -e "$W"
}
trap cleanup_run EXIT
ulimit -c 0
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_RUNTIME_DIR=$W/runtime PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_RUNTIME_DIR" "$W/home" "$W/package"
PY=$HOME/.conda/envs/iotverify/bin/python
F=$W/package/V1.25/1.25.brn
date -Is > "$O/timeline.txt"
pgrep -a qemu-system > "$O/qemu.before.txt" || :
sha256sum sample.fw > "$O/sample.sha256"
{
  cat "$O/sample.sha256"
  file sample.fw
  unzip -l sample.fw
  unzip sample.fw -d "$W/package"
  file "$W"/package/V1.25/*
  echo
  sha256sum "$F"
  xxd -l 256 "$F"
  HOME="$W/home" binwalk "$F"
} > "$O/layout.txt" 2>&1
R=$W/images
{
  "$PY" "$O/extract.py" "$F" "$R"
  ls -lR "$W/package" "$R"
  sha256sum "$R"/*
  file "$R"/*
  for img in "$F" "$R/loader.bin" "$R/main.bin" "$W/package/V1.25/FwUpdateTool.exe"; do
    echo "+ readelf -h $img"
    readelf -h "$img" || echo "readelf rc=$?"
  done
  strings -a "$R/main.bin" | grep -Ei 'Quatro|ThreadX|ARM11|Inferno MAIN' | cut -c1-130 | head -40 || :
} >> "$O/layout.txt" 2>&1
HOME="$W/home" binwalk "$R/main.bin" > "$O/binwalk_main.txt" 2>&1
(
 cd "$HOME/IotAgentQemu"
 "$PY" "$D/emu_boot_probe.py" --help > "$O/help.txt" 2>&1
 rc=0
 "$PY" "$D/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
 echo "$rc" > "$O/boot.exit"
 if [ "$rc" -eq 1 ] && "$PY" -m json.tool "$O/boot.log" >/dev/null; then
   cp "$O/boot.log" "$O/boot.json"
 fi
)
date -Is >> "$O/timeline.txt"
qemu-system-arm --version > "$O/qemu.version"
qemu-system-arm -machine help > "$O/qemu.machines"
# Reproduce exploratory trials as well only when explicitly requested.
if [[ "${1:-}" == --all ]]; then
timeout -k 5 25 "$PY" "$O/run_arm.py" 01-loader loader 1.5
timeout -k 5 25 "$PY" "$O/run_arm.py" 01-main main 1.5
ulimit -c 0
bash out/build.sh out/timer.c
timeout -k 5 15 "$PY" out/run_arm.py 02-main main 0.7 plugin
timeout -k 5 15 "$PY" out/run_arm.py 02-loader loader 0.6 plugin 0xf0031030=0x400000 0xf0031010=1
bash out/build.sh out/board-03.c
timeout -k 5 30 "$PY" out/run_arm.py 03-main main 1 plugin 0xf0037015=0x60
timeout -k 5 30 "$PY" out/run_arm.py 03-loader loader 1 plugin 0xf0037015=0x60
bash out/build.sh out/board-04.c
timeout -k 5 30 "$PY" out/run_arm.py 04-main main 0.7 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x10
timeout -k 5 30 "$PY" out/run_arm.py 04-loader loader 0.7 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x10
bash out/build.sh out/board-05.c
timeout -k 5 30 "$PY" out/run_arm.py 05-main main 1.2 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x10 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111
timeout -k 5 30 "$PY" out/run_arm.py 05-loader loader 1.2 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x10 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111
bash out/build.sh out/board-06.c
timeout -k 5 30 "$PY" out/run_arm.py 06-main main 2 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8
timeout -k 5 30 "$PY" out/run_arm.py 06-loader loader 2 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8
bash out/build.sh out/board-07.c
timeout -k 5 30 "$PY" out/run_arm.py 07-main main 2.4 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 irq
timeout -k 5 30 "$PY" out/run_arm.py 07-loader loader 2.4 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 irq
bash out/build.sh out/board-08.c
timeout -k 5 30 "$PY" out/run_arm.py 08-loader loader 6 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 irq
timeout -k 5 30 "$PY" out/run_arm.py 08-main main 6 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 irq
bash out/build.sh out/board-09.c
timeout -k 5 30 "$PY" out/run_arm.py 09-loader loader 1.3 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000
bash out/build.sh out/board-10.c
timeout -k 5 30 "$PY" out/run_arm.py 10-main main 19 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 irq
timeout -k 5 30 "$PY" out/run_arm.py 10-loader loader 1.8 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000
bash out/build.sh out/board-11.c
timeout -k 5 25 "$PY" out/run_arm.py 11-loader loader 2 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 alias
timeout -k 5 105 "$PY" out/run_arm.py 11-main main 82 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 irq nv tasks
bash out/build.sh out/board-12.c
timeout -k 5 30 "$PY" out/run_arm.py 12-loader loader 1.2 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 alias
bash out/build.sh out/board-13.c
timeout -k 5 30 "$PY" out/run_arm.py 13-main main 14 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 irq nv tasks
bash out/build.sh out/board-14.c
timeout -k 5 30 "$PY" out/run_arm.py 14-main main 4 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 irq nv tasks
timeout -k 5 57 "$PY" out/run_arm.py 15-main main 43 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 irq nv tasks
timeout -k 5 28 "$PY" out/run_arm.py 16-loader loader 6 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 0xf0035020=3 alias window
bash out/build.sh out/board-17.c
# In the original run the 30-second outer timeout interrupted trial 17 (see 17-timeout.txt).
# Leave time for the final register and ss snapshots on a replay.
timeout -k 5 53 "$PY" out/run_arm.py 17-main main 35 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 0xf0046015=0x60 0xf0014014=0x80000000 0xf0035020=3 irq nv tasks 2> "$O/trials/17-wrapper.log" || [ "$?" = 124 ]
bash out/build.sh out/board-18.c
timeout -k 5 30 "$PY" out/run_arm.py 18-loader loader 7 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 0xf0046015=0x60 0xf0014014=0x80000000 0xf0035020=3 alias window irq
timeout -k 5 119 "$PY" out/run_arm.py 19-main main 96 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 0xf0046015=0x60 0xf0014014=0x80000000 0xf0035020=3 irq nv tasks
bash out/build.sh out/board-20.c
timeout -k 5 30 "$PY" out/run_arm.py 20-loader loader 7 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 0xf0046015=0x60 0xf0014014=0x80000000 0xf0035020=3 alias window irq
timeout -k 5 116 "$PY" out/run_arm.py 21-loader loader 94 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 0xf0046015=0x60 0xf0014014=0x80000000 0xf0035020=3 alias window irq nv tasks
bash out/build.sh out/board-22.c
timeout -k 5 87 "$PY" out/run_arm.py 22-loader loader 57 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 0xf0046015=0x60 0xf0014014=0x80000000 0xf0035020=3 0xf0018020=0x2037 alias window irq nv tasks slirp
fi
"$PY" out/arm.py main 1ed610:1c 1ebc60:40 1e3914:3c 486440:88 46b098:68 46e1fc:20 34cc74:2c 31d6a0:20 > out/main-init.txt
"$PY" out/arm.py loader f0801568:40 f0801bb0:10 f0801a84:30 f08021ec:18 f080236c:54 f0810d20:54 > out/loader-init.txt
# Rebuild the final model. This test starts from BRN + erased scratch flash (no nv flag).
bash out/build.sh out/board-22.c
if [[ "${1:-}" == --all ]]; then
# This attempt showed the factory IP differs from the address after persistence.
timeout -k 8 152 "$PY" out/run_arm.py 23-cold loader 100 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 0xf0046015=0x60 0xf0014014=0x80000000 0xf0035020=3 0xf0018020=0x2037 alias window irq tasks slirp home
fi
timeout -k 8 152 "$PY" out/run_arm.py 24-cold loader 100 plugin 0xf0037015=0x60 0xf008c004=0x800 0xf008c808=0x40000 0xf008df10=0x32 0xf008df38=1 0xf00a402c=0xa 0xf00a4070=0x11111 0xf008df08=7 0xf008c80c=0xf 0xf008c448=1 0xf008b004=8 0xf0020144=0x1000 0xf0046015=0x60 0xf0014014=0x80000000 0xf0035020=3 0xf0018020=0x2037 alias window irq tasks slirp home factory_net
bash out/collect.sh 24-cold
head -n 1 out/http.raw
cat out/integrity.txt
