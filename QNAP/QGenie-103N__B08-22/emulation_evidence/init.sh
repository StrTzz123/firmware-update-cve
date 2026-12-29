#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
export LD_LIBRARY_PATH=/lib:/usr/lib
echo '[lab] firmware BusyBox running, launching the observer'
/lab/observe.sh </dev/null >/dev/console 2>&1 &
echo '[lab] PID 1 exec /etc/preinit'
exec /etc/preinit
