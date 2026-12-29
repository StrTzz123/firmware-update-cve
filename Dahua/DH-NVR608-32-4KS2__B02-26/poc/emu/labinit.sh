#!/bin/bash
# B02-26 PoC guest hook. It is added as /labinit to a scratch copy of the vendor RAM-disk rootfs
# and used as init= for the QEMU boot. The vendor rootfs, kernel and /usr/local/bin/upgraded are
# NOT modified: this script only waits for the vendor boot (runlevel 3), starts the vendor upgrade
# daemon with its output on the second serial port, and reports what the PoC leaves behind.
export PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
(
 sleep 1
 /bin/busybox stty 115200 -echo < /dev/ttyS1
 exec </dev/null >/dev/ttyS1 2>&1
 echo '=== B02-26 PoC guest observer (ttyS1) ==='
 uname -a
 id
 rm -f /tmp/pwned /tmp/poc_item_write /tmp/script_result /tmp/extended_script.sh
 # wait until the vendor boot has reached runlevel 3 (getty respawned on ttyS0), max 90 s
 for i in $(seq 1 90); do
   pidof getty >/dev/null 2>&1 && break
   sleep 1
 done
 sleep 5
 echo "=== $(cat /proc/uptime) vendor boot finished; starting unmodified /usr/local/bin/upgraded ==="
 /usr/local/bin/upgraded &
 echo "upgraded pid=$!"
 for i in $(seq 1 30); do
   netstat -lnt 2>/dev/null | grep -q ':3800 ' && break
   sleep 1
 done
 netstat -lntup 2>/dev/null | grep -E 'Proto|3800'
 ls -l /mnt/dom_bin
 echo '=== POC_READY_3800 ==='
 n=0
 while [ $n -lt 200 ]; do
   sleep 2; n=$((n+1))
   if [ -f /tmp/pwned ]; then
     echo "=== $(cat /proc/uptime) MARKER /tmp/pwned FOUND ==="
     echo '--- cat /tmp/pwned'; cat /tmp/pwned
     echo '--- cat /tmp/script_result'; cat /tmp/script_result
     echo '--- cat /tmp/extended_script.sh'; cat /tmp/extended_script.sh
     echo '--- ls -l /tmp'; ls -l /tmp/extended_script.sh /tmp/pwned /tmp/poc_item_write /tmp/script_result
     echo '--- cat /tmp/poc_item_write'; cat /tmp/poc_item_write
     ls -l /mnt/dom_bin
     echo '=== POC_DONE ==='
     # keep reporting until the daemon reboots the device (it does so after every finished upload)
     while :; do
       sleep 4
       echo "=== $(cat /proc/uptime) still up ==="
       ls -l /mnt/dom_bin; ps -eo pid,ppid,user,comm | grep -E 'upgraded|Challenge|sonia'
     done
   fi
 done
) &
exec /sbin/init "$@"
