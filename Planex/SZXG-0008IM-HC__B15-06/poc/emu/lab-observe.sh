#!/bin/sh
# B15-06: runs in the background inside the guest. Binds the expanded /sqfs trees once the firmware's
# /init is running, starts the firmware's own Boa after /etc/rc has staged the web root, then runs
# the PoC against the vendor binaries. (The vendor BusyBox has no sleep applet / shell arithmetic:
# delays are done with ping.)
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
ping -c 35 127.0.0.1 >/dev/null                             # ~29 s: /etc/rc module attempts, then "cp /sqfs/home/web/web_org /webtmp/web"
echo "=== B15-06 observer: /sqfs and /modsqfs bind-mounted, web root staged by vendor /etc/rc (uptime $(cat /proc/uptime)) ==="
ls -l /webtmp/web/index.html
[ -f /etc/forged_marker ] && echo "[[FORGED FIRMWARE MARKER]] /etc/forged_marker: $(cat /etc/forged_marker)"
/bin/boa -c /home/ >/tmp/boa.out 2>&1 &
ping -c 6 127.0.0.1 >/dev/null
netstat -lntup
echo "=== B15-06 PoC begin (uptime $(cat /proc/uptime)) ==="
/bin/sh /lab/poc.sh
echo "=== B15-06 PoC end rc=$? (uptime $(cat /proc/uptime)) ==="
