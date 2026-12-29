#!/usr/bin/env bash
# On Tsinghua: bash ~/lab_runs/B07-10/out/commands.sh [--all]
# Regenerates the logs in out/. --all also replays intermediate board experiments.
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B07-10" || exit 1
set -euo pipefail
umask 077
test ! -e _work/b07_run || { echo 'b07_run is already in use' >&2; exit 1; }
echo '0e27dd35860dad7ec9c029a025d47d3e17f26ffb646c506de07e4a8a33f679a9  sample.fw' | sha256sum -c -
export BASE="$PWD" RUN="$PWD/_work/b07_run" OUT="$PWD/out/rtboot"
mkdir -p "$RUN"/{tmp,cache,config,data} "$OUT"
export TMPDIR="$RUN/tmp" XDG_CACHE_HOME="$RUN/cache" XDG_CONFIG_HOME="$RUN/config" XDG_DATA_HOME="$RUN/data" PYTHONDONTWRITEBYTECODE=1
export PYTHONNOUSERSITE=1
ulimit -c 0
cleanup(){
  rm -rf -- "$RUN"
  rmdir "$BASE/_work" 2>/dev/null || :
}
trap cleanup EXIT
unset FLASH_FILE PULSE NETWORK LONG_RUN
# Includes binwalk, CIMG / JFFS2 extraction, layout and the exact initial GET / tool.
source "$OUT/prepare.sh"
python "$OUT/decode.py" 2a6c+10 1b5e8+28 ef7c+6c 1a430+14 1a5c4+14 107c8+18 1a7b0+18 10710+20 1a748+18 1d6e8+88 d7b0+68 1d85c+80 1f1cc+58 1b454+70 1b358+58 1ffc+28 1baac+30 14354+24 eaaec+34 > "$OUT/boot-path.txt"
sha256sum "$RUN"/rtthread.bin "$RUN"/rtthread.bin.1 "$RUN"/rtt-arc.bin > "$OUT"/decoded.sha256
if [[ ${1:-} == --all ]]; then
python "$OUT/drive.py" bare926 none arm926 2688M
python "$OUT/drive.py" bare1176 none arm1176 2688M
python "$OUT/drive.py" flat1176 none arm1176 4096M
python "$OUT/drive.py" uart none arm1176 4096M -device loader,addr=0xf070007c,data=0x6,data-len=4 -device loader,addr=0xf080007c,data=0x6,data-len=4
python "$OUT/drive.py" uartcpu none arm1176 4096M -device loader,addr=0xf070007c,data=0x6,data-len=4 -device loader,addr=0xf080007c,data=0x6,data-len=4 -d cpu,nochain -dfilter 0xa001a5c4+4
python "$OUT/tx.py" "$OUT/uartcpu" > "$OUT/uartcpu/decoded.txt"
python "$OUT/drive.py" spi0 none arm1176 4096M -device loader,addr=0xf070007c,data=0x6,data-len=4 -device loader,addr=0xf080007c,data=0x6,data-len=4 -device loader,addr=0xf0500028,data=0x6,data-len=4
for name in mmio ssi_probe flash; do bash "$OUT/run_model.sh" "$name"; done
cmp "$OUT/uartcpu/tx.bin" "$OUT/mmio/tx.bin"
name=dmainspect
bash "$OUT/run_model.sh" "$name" -qtest "unix:$RUN/qtest.sock,server=on,wait=off" -qtest-log "$OUT/$name/qtest.log"
PULSE=1 bash "$OUT/run_model.sh" dma -qtest "unix:$RUN/qtest.sock,server=on,wait=off" -qtest-log "$OUT/dma/qtest.log"
for name in reset timer release extended sdempty overlay phy txnic; do
  more=()
  case "$name" in extended|sdempty|overlay|phy|txnic) more=(LONG_RUN=1);; esac
  env "${more[@]}" PULSE=1 bash "$OUT/run_model.sh" "$name" -qtest "unix:$RUN/qtest.sock,server=on,wait=off" -qtest-log "$OUT/$name/qtest.log" -d in_asm,guest_errors
done
fi
# QEMU full-system TCG. run_model.sh invokes drive.py. Each process is reaped before the next.
python "$OUT/profile.py" > "$OUT/profile.log"
if [[ ${1:-} == --all ]]; then
  name=profile
  FLASH_FILE="$RUN/flash-copy.bin" LONG_RUN=1 PULSE=1 bash "$OUT/run_model.sh" "$name" -qtest "unix:$RUN/qtest.sock,server=on,wait=off" -qtest-log "$OUT/$name/qtest.log" -d in_asm,guest_errors
fi
for name in network alternate repeat; do
  unset FLASH_FILE
  if [[ $name == alternate ]]; then export FLASH_FILE="$RUN/flash-copy.bin"; fi
  NETWORK=1 PULSE=1 bash "$OUT/run_model.sh" "$name" -qtest "unix:$RUN/qtest.sock,server=on,wait=off" -qtest-log "$OUT/$name/qtest.log" -d in_asm,guest_errors
done
python "$OUT/collect.py" > "$OUT/collected.log"
cleanup
trap - EXIT
bash "$OUT/verify.sh"

