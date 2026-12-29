uname -a
echo "--- every fwtool/usign/signature reference on the update path (sysupgrade, lib/upgrade/*, cgi-bin/upgrade):"
grep -nE 'fwtool|usign|signif|signature' /sbin/sysupgrade /lib/upgrade/*.sh /www/cgi-bin/upgrade | cut -c1-150
echo "--- files in sbin/lib/usr/bin/usr/sbin/etc/www/cgi-bin that contain a firmware signature check pattern:"
grep -rlE 'fwtool -s|fwtool -S|fwtool_check_signature|sysupgrade\.sig' /sbin /lib /usr/bin /usr/sbin /etc /www/cgi-bin 2>/dev/null
echo "grep rc=$?  (1 = no file contains such a check)"
echo "--- the only 'usign -V' user in the whole rootfs:"
grep -rlE 'usign -V' /sbin /lib /usr/bin /usr/sbin /etc /www/cgi-bin 2>/dev/null
