#!/usr/bin/env bash
# Same board model and options as the recorded stages (vm.sh/board.sh), but the driver runs poc_arm.py
# (HTTP + FTP default credentials + TCP 1023 PoC over loopback hostfwd).
set -euo pipefail
source out/qt242/env.sh
exec 8>"$LAB/_work/qt242/one-vm.lock"
flock -n 8
if pgrep -af '^([^ ]*/)?qemu-system-.*(QT242|B04-20)'; then echo 'QT242 already running'; exit 1; fi
ulimit -c 0
export LAB_NOR=1 LAB_SNAPSHOT=1 RAM=4G
run=$1
gcc -std=gnu11 -Wall -O2 -shared -fPIC out/qt242/at91.c -o _work/qt242/at91.so
python out/qt242/poc_arm.py "$run" -dfilter 0x20000000..0x21ffffff -plugin "_work/qt242/at91.so,uart=out/qt242/$run/usart0.log,events=out/qt242/$run/board.log" >"out/qt242/$run-driver.log" 2>&1
