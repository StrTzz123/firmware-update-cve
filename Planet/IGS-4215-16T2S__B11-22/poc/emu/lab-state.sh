#!/bin/sh
# B11-22: dump the vendor updater's state files in /tmp to the serial console (run via the console shell).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
n=$1
echo "=== STATE $n begin (uptime `cat /proc/uptime`) ==="
ls -l /tmp/
for f in http_uploadfail http_write2filename http_write2partition tmp_img_write_status tmp_fwimg_httpinfo; do
	if [ -f /tmp/$f ]; then
		echo "--- /tmp/$f:"
		cat /tmp/$f
		echo "<<EOF"
	else
		echo "--- /tmp/$f: (absent)"
	fi
done
if [ -f /tmp/tmp_vmlinux.bix ]; then
	echo "--- stored image /tmp/tmp_vmlinux.bix:"
	md5sum /tmp/tmp_vmlinux.bix
else
	echo "--- /tmp/tmp_vmlinux.bix: (absent)"
fi
echo "--- processes:"
ps
echo "=== STATE $n end ==="
