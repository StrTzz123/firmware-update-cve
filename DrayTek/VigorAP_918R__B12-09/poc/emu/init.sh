#!/bin/sh
# Guest init for the B12-09 PoC run (observer + vendor /init). PATH starts with /b12/fake so that a
# guest-internal "reboot" triggered by an emulated-environment condition is logged, not executed.
export PATH=/b12/fake:/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
echo "[B12] exec firmware /init; observer on console"
/bin/sh /b12/observe.sh </dev/console >/dev/console 2>&1 &
exec /init
