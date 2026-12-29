#!/bin/bash
# Inside the disposable VM only.
export HOME=/root LANG=C
unset TZ
mkdir -p /usr/share/zoneinfo/Asia /etc/sysconfig/network-scripts
cp /zone-shanghai /usr/share/zoneinfo/Asia/Shanghai
ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime
echo Asia/Shanghai >/etc/timezone
install_clock=/usr/local/bin/timedatectl
cp /lab-time "$install_clock"
chmod 755 "$install_clock"
cat >/etc/sysconfig/network-scripts/ifcfg-eth0 <<'CFG'
DEVICE=eth0
NAME=eth0
TYPE=Ethernet
BOOTPROTO=none
ONBOOT=yes
IPADDR=10.0.2.15
PREFIX=24
NETMASK=255.255.255.0
HWADDR=52:54:00:04:17:01
CFG
touch /etc/sysconfig/network-scripts/route-eth0
timedatectl status
umask 022
hostname lab6000v
echo "=== LAB INIT ==="
date -u
uname -a
ulimit -n 65536
ulimit -c 0
ip link set lo up
ip link set eth0 up
ip addr add 10.0.2.15/24 dev eth0
ip addr
ip route
/usr/jdk/bin/java -version
/usr/sbin/mysqld --version
app=/usr/tomcat/webapps/6000V/WEB-INF/classes
chmod 755 / /usr /var /var/log /var/lib /run /etc /usr/share /usr/share/mysql
chmod 644 /etc/{passwd,group,nsswitch.conf,hosts}
ls -ld / /var /var/lib /run
chown -R mysql:mysql /var/lib/mysql /run/mysqld /var/log/mysql
dbopts=(--no-defaults --basedir=/usr --datadir=/var/lib/mysql --user=mysql --socket=/run/mysqld/mysqld.sock --pid-file=/run/mysqld/mysqld.pid --bind-address=127.0.0.1 --innodb-buffer-pool-size=64M --innodb-log-file-size=8M --skip-log-bin --secure-file-priv=NULL --skip-ssl --character-set-server=utf8 --collation-server=utf8_general_ci)
run_sql() { /usr/bin/mysql --no-defaults -uroot --protocol=SOCKET --socket=/run/mysqld/mysqld.sock "$@"; }
echo "=== LAB DB ==="
mysqld "${dbopts[@]}" --initialize-insecure > /tmp/mysql-init.log 2>&1
echo "mysqld initialize rc=$?"
cat /tmp/mysql-init.log
mysqld "${dbopts[@]}" >/tmp/mysql.log 2>&1 &
dbpid=$!
for i in $(seq 1 40); do
    if run_sql -e 'SELECT VERSION()' 2>/tmp/sql.err; then break; fi
    kill -0 "$dbpid" 2>/dev/null || break
    sleep 1
done
cat /tmp/sql.err
tail -25 /tmp/mysql.log
pw=$(cat /proc/sys/kernel/random/uuid)
adminpw=$(cat /proc/sys/kernel/random/uuid)
# Only the guest copy is changed. Never read or replay vendor passwords.
sed -i -e 's/^jdbc.username=.*/jdbc.username=lab6000/' -e "s/^jdbc.password=.*/jdbc.password=$pw/" "$app/6000V-jdbc.properties"
if run_sql < "$app/6000V.sql"; then
    echo "6000V.sql imported"
    run_sql <<SQL
SELECT COUNT(*) AS table_count FROM information_schema.tables WHERE TABLE_SCHEMA='6000V';
CREATE USER 'lab6000'@'localhost' IDENTIFIED BY '$pw';
GRANT ALL PRIVILEGES ON \`6000V\`.* TO 'lab6000'@'localhost';
ALTER USER 'root'@'localhost' IDENTIFIED BY '$adminpw';
SQL
    echo "guest db config rc=$?"
fi
unset pw adminpw
echo "=== LAB START ==="
if ! ps -ef >/dev/null; then echo "ps check failed"; poweroff -f; fi
export CATALINA_OPTS="-Xms96m -Xmx512m -Djava.net.preferIPv4Stack=true"
cd /usr/tomcat/bin
/usr/local/bin/pbi_app_daemon.sh > /tmp/daemon.log 2>&1 &
watchdog=$!
for i in $(seq 1 65); do
    grep -Eq 'Server startup in|Server startup \[|Server startup in \[|Server startup in [0-9]|Server startup in.*milliseconds|SEVERE.*Exception.*[Cc]omponent' /usr/tomcat/logs/catalina.out 2>/dev/null && break
    if [ "$i" = 12 ]; then tail -20 /tmp/daemon.log; tail -20 /usr/tomcat/logs/catalina.out; fi
    sleep 1
done
echo "=== DAEMON LOG ==="
tail -30 /tmp/daemon.log
echo "=== TOMCAT LOG ==="
cat /usr/tomcat/logs/catalina.out
echo "=== LAB MEDIA ==="
echo "Before media fallback: srs=$(pidof srs) rtsp=$(pidof rtsp)"
if ! pidof srs >/dev/null; then
    echo 'LAB starting bundled mserver service'
    (cd /usr/local/mserver; ./mserver start) > /tmp/srs-start.log 2>&1 &
fi
if ! pidof rtsp >/dev/null; then
    echo 'LAB starting bundled rtsp foreground service'
    (cd /usr/local/mserver-rtsp; exec ./rtsp) >/tmp/rtsp-start.log 2>&1 &
fi
sleep 5
echo "=== LAB MEDIA LOG ==="
tail -n 30 /tmp/srs-start.log /tmp/rtsp-start.log /usr/local/mserver/mserver.log
echo "=== LAB PS BEGIN ==="
ps -eo pid,ppid,stat,comm
echo "=== LAB PS END ==="
echo "=== LAB NET BEGIN ==="
netstat -lntup
echo "=== LAB NET END ==="
echo "=== LAB PROBE NOW ==="
read -r -t 80 answer
echo "=== LAB AFTER BEGIN ==="
netstat -lntup
echo "=== LAB AFTER END ==="
echo "=== LAB CATALINA FINAL BEGIN ==="
cat /usr/tomcat/logs/catalina.out
echo "=== LAB CATALINA FINAL END ==="
echo "=== LAB TIME REQUESTS ==="
cat /tmp/lab-clock.log
echo "=== LAB APP BEGIN ==="
for log in /usr/log/*.log; do [ ! -f "$log" ] || tail -n 80 "$log"; done
echo "=== LAB APP END ==="
echo "=== LAB TOMCAT FILES ==="
ls -l /usr/tomcat/logs /usr/log /usr/local/mserver-rtsp/logs
echo "=== LAB ACCESS BEGIN ==="
for log in /usr/tomcat/logs/*access*; do [ ! -f "$log" ] || tail -20 "$log"; done
echo "=== LAB ACCESS END ==="
kill "$watchdog" 2>/dev/null
for svc in java srs rtsp mysqld; do killall -TERM "$svc" 2>/dev/null; done
for i in $(seq 1 12); do
    if ! kill -0 "$dbpid" 2>/dev/null; then break; fi
    sleep 1
done
tail -12 /tmp/mysql.log
sync
echo "=== LAB POWER OFF ==="
poweroff -f
sleep 5
reboot -f
