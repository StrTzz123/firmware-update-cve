#!/lab/busybox sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
b=/lab/busybox
snap() {
  echo "@@BEGIN $1"
  $b cat /proc/uptime
  $b uname -a
  $b cat /proc/1/comm
  $b ls -l /tmp/done /tmp/sysinfo
  $b ip addr show
  $b ip route show
  $b ps w
  echo "@@NET $1"
  /bin/netstat -lntup || $b netstat -lntup
  echo "@@END $1"
}
echo '@@OBSERVER'
$b sleep 12
snap early
for n in $($b seq 1 25); do
  [ -e /tmp/done ] && break
  $b sleep 4
  case "$n" in 5|12) snap "wait$n";; esac
done
$b sleep 10
snap original
echo '@@SYSTEM'
$b timeout 5 ubus call system board
$b timeout 5 ubus call system info
echo '[lab] Lua dependency check'
/usr/bin/luajit -v
/usr/bin/luajit -e 'require("uci"); print("Lua UCI import ok")'
$b ls -l /etc/uhttpd.crt
if ! $b ip -4 addr show | $b grep -q 'inet 192.168.10.100/'; then
  link=eth0
  [ ! -d /sys/class/net/br-lan ] || link=br-lan
  echo "[lab] add 192.168.10.100/24 to $link"
  $b ip link set lo up
  $b ip link set eth0 up
  $b ip link set "$link" up
  $b ip addr add 192.168.10.100/24 dev "$link"
fi
if ! $b netstat -lnt | $b grep -q ':80 '; then
  echo '[lab] explicitly starting /etc/init.d/uhttpd start'
  /etc/init.d/uhttpd start &
  $b sleep 10
  if ! $b netstat -lnt | $b grep -q ':80 '; then
    echo '[lab] retry firmware uhttpd main with legacy Linux mmap layout via unlimited stack in a subshell'
    (ulimit -s unlimited; /usr/bin/luajit -e 'require("uci"); print("Lua UCI import ok")'; /etc/init.d/uhttpd start) &
    $b sleep 10
  fi
fi
snap measured
echo '@@LOGREAD'
$b timeout 8 logread
echo '@@DMESG'
$b dmesg
echo '@@COLLECTED'
$b sleep 25
snap after
echo '@@FINISHED'
