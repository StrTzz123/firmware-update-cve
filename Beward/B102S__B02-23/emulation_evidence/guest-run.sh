#!/lab/busybox sh
# Supplemental launcher for the absent /usr/run in this update. No substitute HTTP service.
b=/lab/busybox
echo '=== LAB: /usr/run from compatibility overlay ==='
$b mount -o remount,size=16m /myapp || exit 1
$b tar xzf /usr/ix3000.tar -C /myapp || exit 1
$b tar xzf /usr/device_service.tgz -C /myapp || exit 1
cd /myapp || exit 1
$b ls -l
echo '=== LAB: launch only /myapp/ix3000 ==='
if [ -c /dev/vport0p1 ]; then
    exec >/dev/vport0p1 2>&1
fi
exec /myapp/ix3000
