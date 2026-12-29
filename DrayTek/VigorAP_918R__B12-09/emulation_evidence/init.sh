#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
echo "[B12] exec firmware /init; observer on console"
/bin/sh /b12/observe.sh </dev/console >/dev/console 2>&1 &
exec /init
