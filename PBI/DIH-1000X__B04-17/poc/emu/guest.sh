#!/bin/bash
# Inside the disposable lab VM only (B04-17 report pass; guest environment by the
# Codex emulation pass, see emulation_evidence/README_run.md). Differences from that
# recipe: a longer probe window, a pre-seeded /usr/local/upgrades/bootpoc directory
# and an evidence dump after the probes. Vendor classes, JSPs and binaries are unmodified.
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
# lab fixture: a package directory that is already on disk when the web app boots
mkdir -p /usr/local/upgrades/bootpoc
printf '#!/bin/sh\necho "PBI-POC BOOT: upgrade.sh executed as uid $(id -u)" >/tmp/pbi_boot.txt 2>&1\necho "PBI-POC BOOT: pre-seeded /usr/local/upgrades/bootpoc ran as uid $(id -u)"\nexit 0\n' >/usr/local/upgrades/bootpoc/upgrade.sh
chmod 755 /usr/local/upgrades/bootpoc/upgrade.sh
printf '7.7.7' >/usr/local/upgrades/bootpoc/version.conf
ls -la /usr/local/upgrades /usr/local/upgrades/bootpoc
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
# Only the guest copy is changed: the lab uses its own throw-away database account.
sed -i -e 's/^jdbc.username=.*/jdbc.username=lab6000/' -e "s/^jdbc.password=.*/jdbc.password=$pw/" "$app/6000V-jdbc.properties"
if run_sql < "$app/6000V.sql"; then
    echo "6000V.sql imported"
    run_sql <<SQL
SELECT COUNT(*) AS table_count FROM information_schema.tables WHERE TABLE_SCHEMA='6000V';
SELECT username, role FROM 6000V.user_info ORDER BY role;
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
echo "=== LAB TOMCAT UP ==="
tail -5 /usr/tomcat/logs/catalina.out
for p in $(pidof java); do echo "java pid $p: $(grep -E '^(Uid|Gid):' /proc/$p/status | tr '\n' ' ') cwd=$(readlink /proc/$p/cwd)"; done
echo "=== LAB PROBE NOW ==="
read -r -t 400 answer
echo "=== LAB EVIDENCE BEGIN ==="
echo "--- guest shell: $(id)"
for p in $(pidof java); do
  echo "--- tomcat (java) pid $p"
  grep -E '^(Name|Uid|Gid|PPid):' /proc/$p/status | tr '\n' ' '
  echo
  echo "cmdline: $(tr '\0' ' ' </proc/$p/cmdline | cut -c1-150)"
done
echo "--- ls -la /usr/local/upgrades"
ls -la /usr/local/upgrades
for d in /usr/local/upgrades/*/; do
  echo "--- ls -la $d"
  ls -la "$d"
  [ -f "$d/md5" ] && echo "md5 entry: $(cat "$d/md5")"
  [ -f "$d/version.conf" ] && echo "version.conf: $(cat "$d/version.conf")"
done
echo "--- md5sum (single) of the stored package files, to compare with the md5 entries"
for d in /usr/local/upgrades/evil_nomd5 /usr/local/upgrades/evil_md5; do md5sum "$d/upgrade.sh"; done
jc=$(readlink /proc/$(pidof java | cut -d' ' -f1)/cwd)
echo "--- tomcat working directory: $jc ; ls -la --full-time $jc/pwned.txt /rootpbi_pwned2.txt /tmp/pbi_*.txt"
ls -la --full-time "$jc/pwned.txt" /rootpbi_pwned2.txt /tmp/pbi_*.txt
echo "--- cat $jc/pwned.txt (injected via filename: id>pwned.txt)"
cat "$jc/pwned.txt" 2>&1
echo "--- cat /rootpbi_pwned2.txt (injected via filename: id>${HOME}pbi_pwned2.txt)"
cat /rootpbi_pwned2.txt 2>&1
for f in /tmp/pbi_evil.txt /tmp/pbi_evil2.txt /tmp/pbi_evil3.txt /tmp/pbi_boot.txt; do
  echo "--- cat $f"
  cat "$f" 2>&1
done
echo "--- /usr/log application log (lines matching the PoC):"
grep -h -E 'upload upgrade file|Start Upgrade|PBI-POC|uid=|MD5 checkout|upgrade!|upload file!|delete Upgrade|User Session expired|login success|username or password' /usr/log/*.log | cut -c1-220
echo "--- catalina.out exceptions after the probes:"
grep -n -E 'Exception|SEVERE' /usr/tomcat/logs/catalina.out | tail -15 | cut -c1-200
echo "=== LAB EVIDENCE END ==="
echo "=== LAB AFTER BEGIN ==="
netstat -lntup
echo "=== LAB AFTER END ==="
kill "$watchdog" 2>/dev/null
for svc in java srs rtsp mysqld; do killall -TERM "$svc" 2>/dev/null; done
for i in $(seq 1 12); do
    if ! kill -0 "$dbpid" 2>/dev/null; then break; fi
    sleep 1
done
sync
echo "=== LAB POWER OFF ==="
poweroff -f
sleep 5
reboot -f
