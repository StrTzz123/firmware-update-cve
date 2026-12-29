#!/bin/sh
echo "[lab] rcS reached S99zz_observe after firmware S99 scripts (argument $1)" >/dev/console
cat /proc/uptime >/tmp/rcS.last
