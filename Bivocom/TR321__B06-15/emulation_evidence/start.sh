#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "[lab] launching observer on ttyS1 and vendor /sbin/init as PID 1"
/bin/sh /lab/observe </dev/null >/dev/ttyS1 2>&1 &
exec /sbin/init
