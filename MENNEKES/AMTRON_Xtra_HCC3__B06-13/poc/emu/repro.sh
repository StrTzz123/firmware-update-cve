#!/usr/bin/env bash
# B06-13 - rebuild the QEMU lab pieces from the vendor image and run the firmware-update PoC once
# (full-system Cortex-M4 emulation of the unmodified AMTRON Xtra HCC3 V1.13 application image).
#
# usage: bash poc/emu/repro.sh <AMTRON_HCC3_1_13_10141.bin> [run_name] [FIXCRC=1] [FINISH=1]
#   FIXCRC=0 -> tamper the image but keep the vendor CRC word (negative control: "Not validated")
#   FINISH=0 -> stop after ValidateSWUpdate (no flag, no reset)
# Scratch goes to <report_dir>/_work (delete it afterwards); exactly one QEMU process is started.
set -eu
FW="$1"; RUN="${2:-repro}"; FIXCRC="${3:-1}"; FINISH="${4:-1}"
cd "$(dirname "$0")/../.."
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
W=_work
mkdir -p $W/poc $W/runs $W/tmp $W/cache
cp poc/emu/poc/*.py $W/poc/
# 1) split the image: reset area from the embedded vector table, bank1/bank2 loaded at 0x08010000
( cd $W && TMPDIR=$PWD/tmp XDG_CACHE_HOME=$PWD/cache python -I ../poc/emu/carve.py "$FW" )
# 2) lab board model (Codex board.c + NOR command-set model + WLAN state hook)
gcc -std=gnu11 -Wall -O2 -shared -fPIC poc/emu/board2.c -o $W/board2.so
# 3) boot once and drive the MHCP update API (PIN default candidates: 12345678 / 999999 / 1111)
B0613_WLAN_STATE=0x14 FIXCRC=$FIXCRC FINISH=$FINISH python poc/emu/emu_run.py "$RUN" poc_full
echo "results: $W/runs/$RUN/result.json  console: $W/runs/$RUN/uart5-at-end.txt  HTTP: $W/runs/$RUN/poc/transcript.txt"
