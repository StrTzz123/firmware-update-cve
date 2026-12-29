#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/usr/lib/jvm/java-17-openjdk-armhf/bin
export HOME=/root LANG=C TZ=UTC JAVA_HOME=/usr/lib/jvm/java-17-openjdk-armhf
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
hostname b15
uname -a
for mod in virtio_mmio virtio-rng failover net_failover virtio_net; do insmod /mods/$mod.ko; done
ip link set lo up
ip addr add 10.0.2.15/24 dev eth0
ip link set eth0 up
ip addr show
cd /opt/wsmeasure || poweroff -f
sha256sum wsmeasure.jar
snapshot(){
    echo "== NETSTAT BEGIN $1 =="
    cat /proc/uptime
    netstat -lntup
    echo "== NETSTAT END =="
}
snapshot baseline
echo '== java -version =='
java -version
echo '== java -jar wsmeasure.jar =='
java -Xmx256m -jar wsmeasure.jar
echo "jar_rc=$?"
echo '== java -cp wsmeasure.jar com.hsyco.hsyco =='
java -Xms32m -Xmx320m -XX:ActiveProcessorCount=2 -Djava.awt.headless=true -cp wsmeasure.jar com.hsyco.hsyco > /tmp/launch.log 2>&1 &
pid=$!
echo "java_pid=$pid"
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
    sleep 5
    snapshot "$i"
    if ! kill -0 "$pid" 2>/dev/null; then
        wait "$pid"; echo "main_rc=$?"
        break
    fi
    if [ "$i" = 2 ] || [ "$i" = 6 ]; then tail -n 15 /tmp/launch.log; fi
done
echo '== JVM OUTPUT BEGIN =='
cat /tmp/launch.log
echo '== JVM OUTPUT END =='
ls -al /opt/wsmeasure
ps
snapshot final
echo '== CURL WINDOW =='
sleep 18
snapshot after_curl
if kill -0 "$pid" 2>/dev/null; then
    echo 'Stopping Java after observation'
    kill "$pid"; sleep 2
fi
echo '== END OF OBSERVATION =='
poweroff -f
