#!/bin/sh
# B11-22: remove the state of the previous upgrade case (run before every POST).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
killall handler 2>/dev/null
rm -f /tmp/http_uploadfail /tmp/http_write2filename /tmp/http_write2partition /tmp/tmp_img_write_status
rm -f /tmp/tmp_vmlinux.bix /tmp/tmp_fwimg_httpinfo
echo "=== cleaned, upgrade state files removed (uptime `cat /proc/uptime`) ==="
