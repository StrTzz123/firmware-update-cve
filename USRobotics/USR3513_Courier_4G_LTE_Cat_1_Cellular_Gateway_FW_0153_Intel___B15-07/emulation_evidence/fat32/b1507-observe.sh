#!/bin/sh
# Runs inside this disposable guest. Store evidence on the outer SD filesystem.
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH SYSTEMD_PAGER=cat SYSTEMD_COLORS=0 LC_ALL=C
D=/media/realroot/observed
mkdir -p "$D"
exec > "$D/observer.log" 2>&1
echo '<5>B1507: observer started' > /dev/kmsg
cat /proc/uptime
sleep 29
ip addr show > "$D/interfaces.before.txt" 2>&1
netstat -lntu > "$D/netstat.before.txt" 2>&1
if [ -d /sys/class/net/usb0 ] && [ -d /sys/class/net/br0/bridge ]; then
    echo "Attach the QEMU USB Ethernet adapter to the existing LAN bridge"
    ip link set usb0 up
    ip link set usb0 master br0 || brctl addif br0 usb0
fi
sleep 6
cat /proc/uptime
ip addr show > "$D/interfaces.txt" 2>&1
ip route show > "$D/routes.txt" 2>&1
brctl show > "$D/bridge.txt" 2>&1
netstat -lntu > "$D/netstat.txt" 2>&1
netstat -lntup > "$D/netstat-p.txt" 2>&1
cat /proc/net/tcp /proc/net/tcp6 > "$D/tcp.txt" 2>&1
cat /proc/net/udp /proc/net/udp6 > "$D/udp.txt" 2>&1
df -h > "$D/df.txt"
ls -ld /sys/class/gpio /sys/class/gpio/gpio8 /sys/class/gpio/gpio10 > "$D/gpio.txt" 2>&1
command -v start-stop-daemon > "$D/start-stop-daemon.txt" 2>&1 || echo 'start-stop-daemon not found on PATH' >> "$D/start-stop-daemon.txt"
cat /proc/mounts > "$D/mounts.txt"
uname -a > "$D/uname.txt"
cat /proc/1/comm > "$D/pid1.txt"
systemctl --no-pager --failed > "$D/failed.txt" 2>&1
systemctl --no-pager list-units --type=service --all > "$D/services.txt" 2>&1
systemctl --no-pager show -p Id -p ActiveState -p SubState -p Result -p MainPID -p ExecMainStatus multi-user.target lighttpd.service upgradefw.service sshd.socket systemd-networkd.service modemmanager.service ipstack.service gpiomanager.service > "$D/state.txt" 2>&1
systemctl --no-pager list-sockets > "$D/sockets.txt" 2>&1
sync
echo '<5>B1507: probe window open' > /dev/kmsg
sleep 24
cat /proc/uptime
netstat -lntu > "$D/netstat.after.txt" 2>&1
ip addr show > "$D/interfaces.after.txt" 2>&1
journalctl -b --no-pager -u lighttpd.service -u upgradefw.service -u ipstack.service -u gpiomanager.service -u systemd-modules-load.service > "$D/units.log" 2>&1
journalctl -b --no-pager -u galileo-sketch-reset.service -u xl2tpd.service > "$D/peripherals.log" 2>&1
journalctl -b --no-pager -u prepdevice.service | grep -E '(gpio[0-9]+/|/sys/class/gpio/|Device or resource busy|No such device)' > "$D/prepdevice-gpio.log"
dmesg >  "$D/dmesg.log"
sync
echo '<5>B1507: evidence synced, requesting poweroff' > /dev/kmsg
systemctl --no-block poweroff
