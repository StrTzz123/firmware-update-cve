#!/lab/busybox sh
BB=/lab/busybox
$BB mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
$BB --install -s /lab/bin
export PATH=/lab/bin
mount -t proc proc /proc
mount -t sysfs sys /sys
echo '=== guest diagnostic init, no SRM base ==='
uname -a
for path in /init /sbin/init /bin/sh /lib/ld-linux-aarch64.so.1 /lib/libc.so.6 /usr/sbin/nginx /usr/syno/sbin/nginx; do
   ls -l "$path"
done
ip link set lo up
ip link set eth0 up
ip addr add 192.168.76.10/24 dev eth0
ip addr
echo '=== sample executable with original PT_INTERP ==='
/usr/syno/sbin/synomeshd
echo "synomeshd exit=$?"
echo '=== supplementary Ubuntu loader --list only ==='
for f in /usr/syno/sbin/synomeshd /usr/syno/sbin/synowifidaemon /usr/share/captiveportal/captiveportal.cgi /usr/syno/synoman/webman/forget_passwd.cgi /usr/syno/synoman/webfm/webUI/file_property.cgi /usr/syno/synoman/webapi/lib/libwebapi-mesh-upgrade.so; do
    echo "$f"
    /lab/lib/ld-linux-aarch64.so.1 --library-path /lib:/lab/lib --list "$f"
    echo "list exit=$?"
done
echo '=== diagnostic socket table ==='
echo '<<<NETSTAT>>>'
netstat -lntup
echo '<<<ENDNET>>>'
echo '<<<PROBE>>>'
sleep 40
poweroff -f
