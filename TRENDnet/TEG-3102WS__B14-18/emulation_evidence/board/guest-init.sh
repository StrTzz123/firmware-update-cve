#!/bin/sh
# Only the emulated NIC and observations are added here. Boot the vendor /init as PID 1.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
# Volatile board test in the guest only. Nothing is attached to physical flash.
echo '[B14:board] TEG-3102WS, volatile test environment'
rm -f /dev/mtd1 /dev/mtd2
cp /b14/mtd1 /dev/mtd1
cp /b14/mtd2 /dev/mtd2
if fw_printenv magic_number | grep '^magic_number=0x60520004$'; then
    echo '[B14:board] original fw_printenv read the RAM file'
else
    echo '[B14:board] regular file not accepted, supplying only the two model fields'
    mkdir -p /b14/orig
    cp /bin/fw_printenv /b14/orig/fw_printenv
    for i in fw_printsys fw_setsys fw_setenv; do
        ln -s fw_printenv /b14/orig/$i
    done
    rm -f /bin/fw_printenv
    cat >/bin/fw_printenv <<'BOARD_FIELDS'
#!/bin/sh
case "${0##*/}:$1" in
    fw_printenv:magic_number) echo 'magic_number=0x60520004' ;;
    fw_printenv:rescue_flag) echo 'rescue_flag=rescue' ;;
    *) exec /b14/orig/"${0##*/}" "$@" ;;
esac
BOARD_FIELDS
    chmod 755 /bin/fw_printenv
fi
fw_printenv magic_number
fw_printenv rescue_flag
# The last command in etc/rc is Mercury.snos in this image. Preserve its status.
cat >> /etc/rc <<'RC_TRACE'

b14_rc=$?
echo "[B14:board] Mercury.snos exit=$b14_rc"
exit "$b14_rc"
RC_TRACE


(
  sleep 3
  echo '[B14:network]'
  insmod /b14/mii.ko
  insmod /b14/pcnet32.ko
  sleep 1
  ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
  echo '[B14:configured]'
  for delay in 5 15 20; do
    sleep "$delay"
    echo '[B14:state]'
    uname -a
    cat /proc/uptime
    cat /proc/1/status | grep -E '^(Name|Pid|State):'
    ps
    ls -l /mnt/data/iss_config/current_config/iss.conf /mnt/data/iss_config/current_config/SNCSR.conf
    md5sum /mnt/data/iss_config/current_config/iss.conf /bin/iss_0x60520004.conf
    echo '[B14:ifconfig]'
    ifconfig -a
    echo '[B14:netstat]'
    netstat -lntup || netstat -lntu
    echo '[B14:sockets]'
    cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
    cat /proc/net/unix | grep ubus
    echo '[B14:end]'
  done
) </dev/null >/dev/console 2>&1 &
exec /init

