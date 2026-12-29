#!/bin/bash
set -eu
source out/qt242/env.sh
E=out/qt242
D=_work/qt242
for num in 1222005 3984200 1127292 521032; do grep -q "value = $num =" "$E/populate/usart0.log"; done
sha256sum -c "$E/populate/flash.sha256"
NOR_RESTORE=1 DELAYS="${DELAYS:-0.25 2 7 10 14}" SCRIPT="${SCRIPT:-$E/status.uart}" bash "$E/vm.sh" "$1"
