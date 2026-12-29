#!/usr/bin/env bash
set -euo pipefail
source out/qt242/env.sh
exec 8>"$LAB/_work/qt242/one-vm.lock"
flock -n 8
if pgrep -af '^([^ ]*/)?qemu-system-.*(QT242|B04-20)'; then echo 'QT242 already running'; exit 1; fi
ulimit -c 0
export LAB_NOR=1 LAB_SNAPSHOT=1
bash out/qt242/board.sh "$1"
cat "out/qt242/$1/board.log" "out/qt242/$1/guestnet.txt"
tail -c 680 "out/qt242/$1/usart0.log"
