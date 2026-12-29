#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
export LD_LIBRARY_PATH=/lib:/usr/lib
echo '[lab] firmware BusyBox running, launching the observer'
/lab/busd --bus nvram --sock /lab/nvram_socket </dev/null >/lab/busd.log 2>&1 &
sleep 1
[ -S /lab/nvram_socket ] && echo '[lab] simulated volatile NVRAM ready' || cat /lab/busd.log
export LD_PRELOAD=/lab/labnv.so
/lab/observe.sh </dev/null >/dev/console 2>&1 &
echo '[lab] PID 1 exec /etc/preinit'
exec /etc/preinit
