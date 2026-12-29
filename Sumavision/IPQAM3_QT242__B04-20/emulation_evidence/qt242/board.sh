#!/usr/bin/env bash
set -euo pipefail
source out/qt242/env.sh
gcc -std=gnu11 -Wall -O2 -shared -fPIC out/qt242/at91.c -o _work/qt242/at91.so
run=$1
export RAM=4G DEBUG=in_asm,unimp DELAYS="${DELAYS:-0.2 1.6 2 4}"
python out/qt242/run_arm.py "$run" -dfilter 0x20000000..0x21ffffff -plugin "_work/qt242/at91.so,uart=out/qt242/$run/usart0.log,events=out/qt242/$run/board.log" >"out/qt242/$run-driver.log" 2>&1
