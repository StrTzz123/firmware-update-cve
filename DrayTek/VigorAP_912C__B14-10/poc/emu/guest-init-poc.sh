#!/bin/sh
# B14-10 PoC guest init. Derived from emulation_evidence/guest-init.sh (stage "ui").
# Changes: (1) create the emulated "firmware" partition /dev/mtd1 (16 MiB, erased 0xFF),
#          (2) after the web listener is up, monitor the emulated flash and APM state on ttyS1.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo "=== B14 initramfs: $stage (poc) ==="
insmod /mii.ko
insmod /pcnet32.ko
mount -t proc proc /proc
cp /nor-blank /dev/mtd0
cp /fw-blank /dev/mtd1
chmod 666 /dev/mtd0 /dev/mtd1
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
(
    sleep 12
    echo '=== B14 system ==='
    uname -a
    cat /proc/1/comm
    echo '=== B14 user mode mtd ==='
    cat /b14-mtd
    ls -l /dev/mtd0 /dev/mtd1
    echo "default_admin_creds: Login=$(nvram_get 2860 Login) Password=$(nvram_get 2860 Password) apmc_en=$(nvram_get 2860 apmc_en)"
    echo "factory hash_admin_salt='$(nvram_get 2860 hash_admin_salt)' hash_admin_pw='$(nvram_get 2860 hash_admin_pw)'"
    ifconfig lo 127.0.0.1 up
    ifconfig eth0 192.168.1.2 netmask 255.255.255.0 up
    echo '=== B14 interface setup ==='
    ifconfig eth0 down
    ip link set dev eth0 name br0
    ifconfig br0 192.168.1.2 netmask 255.255.255.0 up
    ps
    echo '=== B14 init listeners ==='
    netstat -lntu
    echo '=== B14 end init listeners ==='
    loops=0
    while [ "$loops" -lt 24 ]; do
        loops=$((loops+1))
        sleep 5
        ifconfig br0 192.168.1.2 netmask 255.255.255.0 up
        if netstat -lnt | grep -qE ':(80|443) +'; then
            echo '=== B14 guest web listener detected ==='
            if [ -e /altcheck ]; then
                nvram_set 2860 Password Zz9qWm2x
                sleep 2
                echo "altcheck: before: hash_admin_salt='$(nvram_get 2860 hash_admin_salt)' hash_admin_pw='$(nvram_get 2860 hash_admin_pw)'"
                echo "altcheck: admin Password is now '$(nvram_get 2860 Password)' (changed with nvram_set in the guest)"
                sleep 1
                echo "altcheck: after:  hash_admin_salt='$(nvram_get 2860 hash_admin_salt)' hash_admin_pw='$(nvram_get 2860 hash_admin_pw)'"
            fi
            break
        fi
    done
    (
        mon=0
        flashed=0
        while [ "$mon" -lt 50 ]; do
            mon=$((mon+1))
            first16=$(head -c 16 /dev/mtd1 | hexdump -v -C | head -n 1 | cut -c9-40)
            nonff16=$(head -c 16 /dev/mtd1 | tr -d '\377' | wc -c)
            echo "=== B14 pocmon $mon uptime=$(cut -d' ' -f1 /proc/uptime) mtd1_first16=$first16 nonff16=$nonff16 ==="
            ls -l /var/apmtempfw 2>&1
            logread 2>/dev/null | grep -E 'APM|apmtemp|Reboot|firmware' | tail -n 6
            netstat -lnt 2>/dev/null | grep -E ':(80|443) +'
            ps | grep -E 'goahead|mtd|dd |reboot|sleep|dray_apm' | grep -v grep
            if [ "$nonff16" != "0" ]; then
                flashed=$((flashed+1))
                if [ "$flashed" -ge 5 ]; then
                    echo '=== B14 emulated firmware partition after PoC ==='
                    ls -l /dev/mtd1
                    n=$(tr -d '\377' < /dev/mtd1 | wc -c)
                    echo "fw_bytes_not_ff=$n"
                    hexdump -C /dev/mtd1 | head -n 14
                    echo "--- bytes around the end of the written region (offset $((n - 64))) ---"
                    hexdump -C -s $((n - 64)) -n 80 /dev/mtd1
                    echo '=== B14 end pocmon ==='
                    break
                fi
            fi
            sleep 2
        done
    ) >/dev/ttyS1 2>&1
    sleep 3
    echo '=== B14 ps ==='
    ps
    echo '=== B14 netstat ==='
    netstat -lntup 2>/dev/null
    echo '=== B14 end netstat ==='
    echo '=== B14 done ==='
) </dev/null >/dev/console 2>&1 &
exec /etc/preinit
