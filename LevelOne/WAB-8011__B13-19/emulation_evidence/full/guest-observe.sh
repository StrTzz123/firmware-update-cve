#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
report() {
    name="$1"
    shift
    echo "@@BEGIN $name"
    "$@"
    echo "@@END $name $?"
}
mark() {
    echo "=== $1 ==="
    cat /proc/uptime
    echo "PID 1:"
    readlink /proc/1/exe
    tr '\000' ' ' < /proc/1/cmdline; echo
    if [ -e /tmp/lab-rc-finished ]; then
        echo "rcS reached the final observer hook at uptime:"
        cat /tmp/lab-rc-finished
    else
        echo "no rcS completion marker yet"
    fi
}
echo "=== QEMU guest observer ==="
sleep 1
uname -a
echo "Loading Malta PCnet modules"
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
report modules cat /proc/modules
sleep 6
mark early
report ps-early ps w
report net-early ifconfig -a
report board-early ls -l /dev/mtdblock5 /proc/mtd
n=0
while [ "$n" -lt 85 ] && [ ! -e /tmp/lab-rc-finished ]; do
    case "$n" in
        16) report logread-early logread ;;
        23|49|73) mark "waiting-$n"; report "ps-wait-$n" ps w ;;
    esac
    sleep 1
    n=$((n+1))
done
sleep 3
mark original
report ps-original ps w
report net-original ifconfig -a
report listen-original netstat -lntup
# Add a dedicated transport IP after the boot sequence, leaving UCI untouched.
echo '=== temporary PCnet address for loopback forwarding ==='
ip link set eth0 up
ip addr add 10.0.2.15/24 dev eth0
sleep 2
report interfaces ifconfig -a
report addresses ip addr show
report routes route -n
report netstat netstat -lntup
report listeners netstat -lntu
report processes ps w
board_status() {
    ls -l /dev/mtdblock5 /proc/mtd /rom/etc/config/systemconf/psmode.conf
    if [ -f /dev/mtdblock5 ]; then
        /usr/sbin/macmanage get /dev/mtdblock5 | grep -E '^MAC[123]='
    fi
}
web_sockets() {
    for daemon in mini_httpd uhttpd iperf3; do
        for p in $(pidof "$daemon"); do
            echo "PID $p $daemon"
            ls -l /proc/"$p"/fd/ | grep 'socket:'
        done
    done
}
report board board_status
report tcp cat /proc/net/tcp
report tcp6 cat /proc/net/tcp6
report udp cat /proc/net/udp
report udp6 cat /proc/net/udp6
report web-sockets web_sockets
echo '@@CURL_READY'
sleep 22
mark late
report netstat-late netstat -lntup
report ps-late ps w
report late-tcp6 cat /proc/net/tcp6
report late-sockets web_sockets
report late-addresses ip addr show
report dmesg dmesg
report messages cat /var/log/messages
report logread logread
echo '@@OBS_DONE'
