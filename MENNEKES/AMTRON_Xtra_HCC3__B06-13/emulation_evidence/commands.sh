#!/usr/bin/env bash
# Run on Tsinghua as: bash ~/lab_runs/B06-13/out/commands.sh
set -eu
# EXTRA_HTTP=1 additionally checks GET / on the port observed in LAN slot 2.
# The as-recorded runs used 80 and 25000.
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B06-13"
BASE="$PWD"; W="$BASE/_work"; SRC="$BASE/out"
O="$SRC/replay-$(date +%Y%m%d-%H%M%S)-${BASHPID}"
export B0613_OUT="$O"
echo "Replay outputs in $O"
umask 077
ulimit -c 0
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" PYTHONPYCACHEPREFIX="$W/cache/pycache" PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
if [ -e "$W" ] || [ -L "$W" ]; then echo "$W exists, not removing pre-existing data" >&2; exit 1; fi
mkdir "$W"
cleanup() {
  cd "$BASE"
  pgrep -a qemu-system | awk '{print $1,$2}' > "$O/qemu-after.txt" || true
  rm -rf -- "$W"
  sha256sum -c "$SRC/sample.sha256" > "$O/verify.txt"
}
trap cleanup EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$O"
pgrep -a qemu-system | awk '{print $1,$2}' > "$O/qemu-before.txt" || true
cp "$SRC/sample.sha256" "$O/sample.sha256"
sha256sum -c "$O/sample.sha256"
{ hostname; uname -srmo; date -Is; python -V; qemu-system-arm --version; gcc --version | head -1; sha256sum emu_boot_probe.py; } >"$O/environment.txt"
runlog() {
  local name=$1; shift
  local rc=0
  "$@" > "$O/$name" 2>&1 || rc=$?
  printf '%s\t%s\n' "$name" "$rc" >> "$O/status.tsv"
}
printf 'log\texit\n' >"$O/status.tsv"
runlog binwalk.txt binwalk sample.fw
runlog archive.log 7z l sample.fw
runlog extract.log binwalk -e -C "$W" sample.fw
runlog squashfs.log unsquashfs -s sample.fw
{
  sha256sum sample.fw
  stat -c '%n %s bytes' sample.fw
  file sample.fw
  readelf -h sample.fw || echo "readelf exit=$?"
  od -Ax -tx4 -N32 sample.fw
  echo "binwalk -e output (before carving, excluding temp/cache):"
  find _work -mindepth 1 -maxdepth 4 ! -path '_work/cache*' ! -path '_work/tmp*' -print
  python "$SRC/unpack.py"
  echo "Extracted files (relative to run directory):"
  find _work/extracted -type f -printf '%p %s bytes\n' | sort
  find _work/extracted -type f -exec file {} + | sort
  echo "Main application image (unaltered):"
  readelf -h _work/extracted/application.bin || echo "readelf exit=$?"
} >"$O/layout.txt" 2>&1
cd "$HOME/IotAgentQemu"
runlog help.txt "$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --help
rc=0
"$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --rootfs "$W/extracted" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1 || rc=$?
printf 'boot.log\t%s\n' "$rc" >> "$O/status.tsv"
cd "$BASE"
# The harness returns early on UnsupportedArch and does not write --json.
if python -m json.tool "$O/boot.log" >/dev/null 2>&1; then cp "$O/boot.log" "$O/boot.json"; fi

python "$SRC/boot_notes.py" > "$O/boot_notes.txt"
cmp sample.fw _work/extracted/application.bin
cat _work/bank1.bin _work/bank2.bin | cmp sample.fw -
gcc -std=gnu11 -Wall -O2 -shared -fPIC "$SRC/board.c" -o "$W/board.so"
# The supervisor passes two file descriptors. Do not launch command.txt on its own.
# Set FULL=1 to include the intermediate fault runs and frozen-clock controls.
modes="final"
if [ "${FULL:-0}" = 1 ]; then modes="stock memory clocks extmem blank otp uart adc lan long rtc final"; fi
for mode in $modes; do
  runlog "$mode.log" timeout -k 5 180 python "$SRC/boot_mcu.py" "$mode"
  if test -e "$O/$mode/pid.txt" && ! test -s "$O/$mode/exit.txt"; then
    echo "Previous VM not confirmed stopped. Aborting." >&2
    exit 1
  fi
  if [ "$mode" != stock ]; then grep -q 'exit 0, reaped' "$O/$mode/exit.txt"; fi
done
python "$SRC/evidence.py" final

