#!/bin/sh
# Lab stub installed as /sbin/reboot (normally a BusyBox symlink): records the vendor reboot request
# instead of restarting the RAM guest, so that the post-upgrade state can still be inspected.
echo "[lab] /sbin/reboot $* (suppressed by lab stub)" > /dev/console
echo "$(cut -d. -f1 /proc/uptime) $0 $*" >> /tmp/lab-reboot.log
