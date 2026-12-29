/sbin/ubusd >/tmp/ubusd.log 2>&1 &
sleep 1
/sbin/rpcd >/tmp/rpcd.log 2>&1 &
sleep 1
/usr/bin/routerd >/tmp/routerd.log 2>&1 &
sleep 3
killall uhttpd 2>/dev/null
sleep 1
(cd /www && /usr/sbin/uhttpd -f -h /www -p 0.0.0.0:80 -u /ubus >/tmp/uhttpd.log 2>&1 &)
sleep 3
ps | grep -E 'ubusd|rpcd|routerd|uhttpd' | grep -v grep | cut -c1-90
echo "--- ubus list:"; ubus list
echo "--- routerd object:"; ubus -v list routerd 2>&1 | head -14
echo "--- uhttpd log:"; cat /tmp/uhttpd.log
echo "--- rpcd log:"; tail -4 /tmp/rpcd.log
echo "--- routerd log:"; tail -4 /tmp/routerd.log
