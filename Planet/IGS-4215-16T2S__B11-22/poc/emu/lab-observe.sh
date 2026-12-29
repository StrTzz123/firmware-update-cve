#!/bin/sh
# B11-22: runs in the background inside the guest. Waits until the firmware's unmodified /etc/rc has configured
# the network interfaces (end of the script), then starts the firmware's own Boa with the shipped /etc/boa.conf.
# The vendor BusyBox has no sleep/grep applets (and its sh has no $(...)): delays are done with ping, matching
# with case patterns and command substitution with backticks.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40; do
	case "`ifconfig eth0 2>/dev/null`" in *192.168.1.254*) break;; esac
	ping -c 1 127.0.0.1 >/dev/null 2>&1
done
ping -c 3 127.0.0.1 >/dev/null 2>&1
echo "=== B11-22 observer: /etc/rc finished, eth0 configured (uptime `cat /proc/uptime`) ==="
ifconfig
/bin/boa -c /etc >/tmp/boa.out 2>&1 &
ping -c 10 127.0.0.1 >/dev/null 2>&1
echo "--- boa stderr/stdout:"; cat /tmp/boa.out
echo "--- listening sockets:"
netstat -lntu
echo "--- processes:"
ps
echo "=== RC READY ==="
