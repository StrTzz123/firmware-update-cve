#!/bin/sh
# In the disposable ui guest only, log unsupported board reset requests.
{
    echo "=== B14 reset requested at $(cat /proc/uptime) ==="
    p=$PPID
    for n in 1 2 3; do
        test -r "/proc/$p/comm" || break
        echo "pid=$p comm=$(cat /proc/$p/comm)"
        p=$(awk '/^PPid:/{print $2}' "/proc/$p/status")
    done
    echo "=== B14 reset not implemented in this guest ==="
} >/dev/console
exit 1
