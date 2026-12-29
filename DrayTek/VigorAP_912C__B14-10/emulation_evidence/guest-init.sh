#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo "=== B14 initramfs: $stage ==="
insmod /mii.ko
insmod /pcnet32.ko
if [ "$stage" != plain ]; then
    mount -t proc proc /proc
    cp /nor-blank /dev/mtd0
    export LD_PRELOAD=/lib/b14-mtd.so
    export pi_init_env="LD_PRELOAD=/lib/b14-mtd.so"
    echo '=== B14 volatile Config ==='
    ralink_init renew 2860 /etc_ro/Wireless/RT2860AP/RT2860_default_vlan >/tmp/renew.log 2>&1 &
    initializer=$!
    sleep 2
    if kill -0 "$initializer" 2>/dev/null; then
        echo "Config initializer still busy"
    else
        wait "$initializer"
        echo "renew exit $?"
    fi
    grep -Ei 'could not|error|failed|not found|no such' /tmp/renew.log | head -12
    umount /proc
fi
(
    sleep 12
    echo '=== B14 system ==='
    uname -a
    cat /proc/1/comm
    cat /proc/mtd
    if [ "$stage" != plain ]; then
        echo "=== B14 user mode mtd ==="
        cat /b14-mtd
        ( echo "factory LAN check"; nvram_get 2860 lan_ipaddr ) &
    fi
    ifconfig lo 127.0.0.1 up
    ifconfig eth0 192.168.1.2 netmask 255.255.255.0 up
    if [ "$stage" = lan ] || [ "$stage" = ui ]; then
        echo '=== B14 interface setup ==='
        ifconfig eth0 down
        ip link set dev eth0 name br0
        if [ -d /sys/class/net/br0 ]; then
            lanif=br0
        else
            lanif=eth0
        fi
        ifconfig "$lanif" 192.168.1.2 netmask 255.255.255.0 up
        ls -l /dev/ttyS1
    fi
    ifconfig -a
    ps
    echo '=== B14 init listeners ==='
    netstat -lntu
    echo '=== B14 end init listeners ==='
    if [ "$stage" = plain ]; then
        echo '=== B14 Config read check ==='
        ralink_init show 2860 2>&1 | grep -Ei 'could not|error|failed|not found|no such'
        if ! pidof goahead >/dev/null; then
            echo '=== B14 diagnostic launch of goahead ==='
            ( /bin/goahead; echo "goahead exit $?" ) &
        fi
    fi
    if [ "$stage" = lan ] || [ "$stage" = ui ]; then
        snapshot() {
            echo '=== B14 guest snapshot ==='
            cat /proc/uptime
            ifconfig -a
            ps
            echo '=== B14 netstat ==='
            netstat -lntu
            echo '=== B14 end netstat ==='
            netstat -lntup
            cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
            ls -l /proc/[0-9]*/fd/* 2>/dev/null | grep 'socket:'
            echo '=== B14 end snapshot ==='
        }
        loops=0
        while [ "$loops" -lt 20 ]; do
            loops=$((loops+1))
            sleep 5
            ifconfig "$lanif" 192.168.1.2 netmask 255.255.255.0 up
            if [ $((loops % 4)) -eq 0 ]; then
                echo "=== B14 waiting $loops ==="
                snapshot >/dev/ttyS1 2>&1
            fi
            if netstat -lnt | grep -qE ':(80|443) +'; then
                echo '=== B14 guest web listener detected ==='
                sleep 3
                break
            fi
        done
        snapshot >/dev/ttyS1 2>&1
    fi
    sleep 6
    echo '=== B14 ps ==='
    ps
    echo '=== B14 netstat ==='
    netstat -lntu
    echo '=== B14 end netstat ==='
    echo '=== B14 proc ==='
    cat /proc/net/tcp /proc/net/udp
    echo '=== B14 probes ==='
    sleep 18
    if [ "$stage" = lan ] || [ "$stage" = ui ]; then
        snapshot >/dev/ttyS1 2>&1
    fi
    echo '=== B14 netstat2 ==='
    netstat -lntu
    echo '=== B14 end netstat2 ==='
    echo '=== B14 done ==='
) </dev/null >/dev/console 2>&1 &
exec /etc/preinit
