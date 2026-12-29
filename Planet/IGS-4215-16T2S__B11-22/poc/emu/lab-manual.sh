#!/bin/sh
# B11-22: run the firmware's own upgrade job by hand so that its output is visible (control case):
# polld normally runs "handler -f fwupgrade 1> /dev/null 2> /dev/null &" after the CGI signals it.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "=== manual run: handler -f fwupgrade ==="
handler -f fwupgrade
echo "=== handler exit code $? (uptime `cat /proc/uptime`) ==="
