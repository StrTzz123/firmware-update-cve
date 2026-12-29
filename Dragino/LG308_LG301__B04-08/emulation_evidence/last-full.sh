#!/bin/sh
{
    echo "[lab] rcS reached S99zz_observe after firmware S99 scripts (argument $1)"
    cat /proc/uptime >/tmp/rcS.last
    ls -ld /var /var/run /tmp/run /tmp/run/ubus.sock
    if [ -S /tmp/run/ubus.sock ] && [ ! -e /var ] && [ ! -L /var ]; then
        echo '[lab] restoring absent factory symlink /var -> tmp in RAM'
        ln -s tmp /var
    fi
    ls -ld /var /var/run /var/run/ubus.sock
} >/dev/console 2>&1
