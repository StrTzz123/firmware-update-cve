#!/bin/sh
# B06-16 guest observer (ttyS1): read-only samples of the running vendor user space.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '=== observer online, ttyS1 ==='
while true; do
	sleep 10
	echo '=== SNAPSHOT ==='
	cat /proc/uptime
	echo '=== BOOT ==='
	echo "pid1=$(cat /proc/1/comm)"
	if [ -e /tmp/sys_booting ]; then echo 'sys_booting=present'; else echo 'sys_booting=absent'; fi
	echo '=== END BOOT ==='
	echo '=== PROCESSES ==='
	ps w
	echo '=== END PROCESSES ==='
	echo '=== LISTENERS ==='
	netstat -lntp 2>/dev/null || netstat -lnt
	echo '=== END LISTENERS ==='
	echo '=== POC MARKERS ==='
	ls -l /www/b0616_poc.txt /www/b0616_gate.txt /tmp/firmware.img /tmp/b0616_forged.img 2>&1
	echo '--- /www/b0616_poc.txt ---'
	cat /www/b0616_poc.txt 2>&1
	echo '--- /www/b0616_gate.txt ---'
	cat /www/b0616_gate.txt 2>&1
	echo '=== END POC MARKERS ==='
	echo '=== LOG ==='
	tail -12 /var/log/messages 2>&1
	echo '=== END LOG ==='
	echo '=== END SNAPSHOT ==='
done
