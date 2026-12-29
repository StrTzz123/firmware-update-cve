#!/bin/sh
# Lab hook installed three times in the guest RAM copy of /etc/rc.d (see prepare.py):
#   S99Z_varcheck  - runs BEFORE the firmware's S99auto_update (ASCII: 'Z' < 'a')
#   S99b_varcheck  - runs AFTER  S99auto_update
#   S99zz_observe  - last boot script, marks the end of rcS
# etc/init.d/auto_update of the firmware removes /var when /dev/mtd6 (the flash
# partition holding the provisioning key) is absent, which breaks ubus/logread for
# later CGI pages. The second hook only re-creates the vendor symlink /var -> tmp
# in guest RAM. No firmware file is replaced and no authentication logic is touched.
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
} >/dev/console 2>&1
