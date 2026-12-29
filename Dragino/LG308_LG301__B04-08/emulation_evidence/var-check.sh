#!/bin/sh
# Two check points around S99auto_update, no firmware file replaced.
{
    echo "[lab] $0 $1"
    ls -ld /var /tmp/run/ubus.sock /var/run/ubus.sock
    case "$0" in
        *S99b_varcheck|*S99zz_observe)
            if [ -S /tmp/run/ubus.sock ] && [ ! -e /var ] && [ ! -L /var ]; then
                echo '[lab] restoring missing /var -> tmp in guest RAM'
                ln -s tmp /var
            elif [ -S /tmp/run/ubus.sock ] && [ -d /var ] && [ ! -L /var ] && [ ! -e /var/run ]; then
                echo '[lab] keeping new /var and linking absent run directory to /tmp/run'
                ln -s /tmp/run /var/run
            fi
            ls -ld /var /var/run /var/run/ubus.sock
            ;;
    esac
    case "$0" in
        *S99zz_observe)
            echo "[lab] rcS reached S99zz_observe after firmware S99 scripts (argument $1)"
            cat /proc/uptime >/tmp/rcS.last
            ;;
    esac
} >/dev/console 2>&1
