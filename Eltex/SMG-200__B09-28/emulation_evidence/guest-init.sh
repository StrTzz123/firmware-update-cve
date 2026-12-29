#!/bin/sh
export PATH=/sbin:/usr/sbin:/bin:/usr/bin
echo "[lab] prepare eMMC aliases for rc.emmc on virtio"
ls -l /dev/vd* /dev/hvc*
if [ -b /dev/vda4 ]; then
    ln -s /dev/vda /dev/mmcblk0
    for n in 1 2 3 4; do ln -s /dev/vda$n /dev/mmcblk0p$n; done
fi
observe() {
    for delay in 5 10 15 20 20 20 20; do
        sleep "$delay"
        echo '--- SNAPSHOT ---'
        cat /proc/uptime
        date
        cat /proc/mounts
        echo '--- IP ---'
        ifconfig -a
        route -n
        echo '--- NETSTAT ---'
        netstat -lntup || netstat -lntu
        echo '--- SS ---'
        ss -lntup
        echo '--- PS ---'
        ps
        echo '--- FILES ---'
        ls -ld /tmp/fs/install /tmp/fs_upd/install /usr/bin/smg/webspp /home/web /tmp/logs/*
        echo '--- END ---'
    done
}
if [ -c /dev/hvc0 ]; then
    observe </dev/null >/dev/hvc0 2>&1 &
else
    observe </dev/null >/dev/console 2>&1 &
fi
echo "[lab] exec /sbin/init"
exec /sbin/init
