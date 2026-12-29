#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
snapshot() {
    echo "=== B16: SNAPSHOT $1 ==="
    cat /proc/uptime
    ps
    echo "=== B16: NETSTAT $1 ==="
    netstat -lntup || netstat -lntu
    echo "=== B16: END NETSTAT $1 ==="
}
probe() {
    snapshot "$1"
    echo "=== B16: PROBE $1 ==="
    read -r ack </dev/console
    echo "=== B16: PROBED $1 ==="
}
sleep 2
echo '=== B16: rcS returned ==='
cat /etc/os-release
cat /proc/cmdline
ip addr show
ip route show
lsmod
snapshot rcS
echo '=== B16: board module, normal load without force ==='
ls -l /proc/mtd /sys/class/uio /dev/uio* /dev/mtd*
insmod /lib/modules/board/mscc_bsp.ko
echo "mscc_bsp insmod rc=$?"
dmesg | tail -n 12
echo '=== B16: vendor service command from /etc/mscc/service/switch_app.service ==='
ASAN_OPTIONS=alloc_dealloc_mismatch=0 LD_PRELOAD=/lib/btsig.so /usr/bin/switch_app &
sw=$!
echo "switch_app pid=$sw"
sleep 10
if kill -0 "$sw" 2>/dev/null; then
    echo "switch_app alive"
    cat /proc/$sw/status | head -n 10
else
    wait "$sw"
    echo "switch_app rc=$?"
fi
ls -l /tmp/switch_app.ready /tmp/hiawatha/hiawatha.conf
probe switch
if [ ! -e /tmp/switch_app.ready ] && ! netstat -lnt | grep -q ':80 '; then
    echo '=== B16: manual Hiawatha, original default config ==='
    /usr/sbin/hiawatha -v
    /usr/sbin/hiawatha -d &
    def=$!
    sleep 3
    probe default
    if kill -0 "$def" 2>/dev/null; then kill -TERM "$def"; fi
    wait "$def"; echo "default Hiawatha rc=$?"
    sleep 1
    echo '=== B16: manual Hiawatha, static custom UI only ==='
    mkdir -p /tmp/web-lab
    cp /etc/hiawatha/mimetype.conf /etc/hiawatha/cgi-wrapper.conf /tmp/web-lab/
    sed -e 's|^WebsiteRoot = .*|WebsiteRoot = /var/www/custom|' -e 's|^StartFile = .*|StartFile = login.htm|' /etc/hiawatha/hiawatha.conf >/tmp/web-lab/hiawatha.conf
    grep -E '^WebsiteRoot|^StartFile' /tmp/web-lab/hiawatha.conf
    /usr/sbin/hiawatha -c /tmp/web-lab -d &
    ui=$!
    sleep 3
    probe custom
    for x in /var/log/system.log /var/log/error.log /var/log/access.log; do
        if [ -f "$x" ]; then echo "=== B16: $x ==="; cat "$x"; fi
    done
    if kill -0 "$ui" 2>/dev/null; then kill -TERM "$ui"; fi
    wait "$ui"; echo "custom Hiawatha rc=$?"
fi
echo '=== B16: dmesg ==='
dmesg
echo '=== B16: END dmesg ==='
echo '=== B16: observation complete, returning to init ==='
exit 0
