#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$HOME/lab_runs/B13-20"
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export TMPDIR=$PWD/_work/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$PWD/_work/cache XDG_CONFIG_HOME=$PWD/_work/config
v=${1:-6.17.02}
tag=${2:-main}
R=${B13_RESULTS:-$PWD/out}
K=$HOME/datasets/kernels/arm_virt
fw=_work/$v/rootfs
r=_work/guest-$tag
mkdir "$r"
cp -a "$fw"/. "$r/"
mkdir "$r/lab"
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$r/lab/"
ln -s sbin/init "$r/init"
cat >"$r/lab/setup" <<'GUEST'
#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '=== LAB: kernel and virtual NIC ==='
uname -a
cat /etc/default/firmware_version.conf
for i in virtio_mmio failover net_failover virtio_net; do
    insmod /lab/$i.ko
    echo "insmod $i rc=$?"
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
ifconfig -a
echo '=== LAB: handing off to rcS ==='
GUEST
cat >"$r/lab/status" <<'GUEST'
#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo "=== SNAP $1 ==="
cat /proc/uptime
echo "=== NET $1 ==="
netstat -lntue || netstat -ln
for name in aistreamer dropbear SysMnd wan_daemon vsftpd snmpd udhcpc; do
    for p in $(pidof "$name"); do
        echo "$name pid=$p"
        ls -l "/proc/$p/fd" | grep 'socket:' 
    done
done
echo "=== ENDNET $1 ==="
ifconfig -a
echo "alive check failures"
cat /var/run/alive_check_fail_counter
ps
ls -l /var/www /etc/default/devcap /etc/config/update.conf /dev/ISP /dev/memalloc /dev/video0
cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
echo "=== ENDSNAP $1 ==="
GUEST
chmod 755 "$r"/lab/{setup,status}
sed -i -e 's/^ttyAM0:/ttyAMA0:/' -e 's/-t ramfs mdev \/dev/-t devtmpfs devtmpfs \/dev/' -e '/^::sysinit:\/bin\/echo \/sbin\/mdev/d' -e 's@^::sysinit:/sbin/mdev -s@::sysinit:/lab/setup@' "$r/etc/inittab"
# Observe the return status in a subshell, preserving the original argv and background launch.
sed -i 's@^\([ \t]*\)aistreamer &$@\1( aistreamer; rc=$?; echo "=== LAB normal aistreamer exit=$rc ===" ) \&@' "$r/etc/init.d/streaming"
grep -q 'LAB normal' "$r/etc/init.d/streaming"
diff -u "$fw"/etc/init.d/streaming "$r"/etc/init.d/streaming >"$R/$tag-streaming.diff" || test $? -eq 1
diff -u "$fw"/etc/inittab "$r"/etc/inittab >"$R/$tag-inittab.diff" || test $? -eq 1
(cd "$r"; find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1) >"_work/$tag.cpio.gz" 2>"$R/$tag-pack.log"

