#!/usr/bin/env bash
set -euo pipefail
source out/env.sh
gcc -std=gnu11 -Wall -O2 -shared -fPIC out/at91.c -o _work/at91.so
run=$1
export RAM=4G DEBUG=in_asm,unimp DELAYS="${DELAYS:-0.2 1.6 2 4}"
python out/run_arm.py "$run" -dfilter 0x20000000..0x21ffffff -plugin "_work/at91.so,uart=out/$run/usart0.log,events=out/$run/board.log" >"out/$run-driver.log" 2>&1
