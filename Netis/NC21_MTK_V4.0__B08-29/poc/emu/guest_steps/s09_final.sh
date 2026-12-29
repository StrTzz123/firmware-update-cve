echo "--- what www/cgi-bin/upgrade accepted and handed to 'sysupgrade -F -c' (/tmp/system.img):"
ls -l /tmp/system.img 2>&1
md5sum /tmp/system.img 2>&1
echo "md5 of crafted_fwtool.bin as computed on the host: 6f5b567653f6136250e475ed4c9ed818"
echo "--- processes started by the CGI after the check passed:"
ps | grep -E 'sysupgrade|mtd' | grep -v grep | cut -c1-110
echo "--- guest console log (last lines):"
dmesg | tail -3 | cut -c1-120
