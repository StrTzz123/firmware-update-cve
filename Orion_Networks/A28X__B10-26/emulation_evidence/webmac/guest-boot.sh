#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
exec </dev/console >/dev/console 2>&1
echo '[lab] Starting original rootfs on Malta'
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /var/run /var/log /var/tmp /mnt/sata0 /run
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
ifconfig -a
echo 0 > /proc/sys/kernel/core_uses_pid
echo /dev/null >/proc/sys/kernel/core_pattern
stty -F /dev/ttyS1 115200
/lab/observe </dev/null >/dev/ttyS1 2>&1 &
case "$(cat /proc/cmdline)" in
  *labmode=malta*|*labmode=web*)
      case "$(cat /proc/cmdline)" in
         *labmode=webfs*|*labmode=webmac*)
             echo '[lab] using extracted /boot and RAM /data instead of unavailable UBIFS volumes'
             sed '/^ubi[02]:/d' /etc/fstab > /lab/fstab
             cp /lab/fstab /etc/fstab
             mount -t tmpfs -o size=24m tmpfs /data
             mkdir -p /data/flash
             ls -l /boot
             case "$(cat /proc/cmdline)" in
               *labmode=webmac*)
                 cat >/etc/rc.d/rc3.d/S19lab_net <<'INIT'
#!/bin/sh
mkdir -p /tmp/dm
if [ ! -s /tmp/dm/.sysmac ]; then
    mac=$(cat /sys/class/net/eth0/address | tr -d ':' | sed 's/^\(....\)\(....\)\(....\)$/\1.\2.\3/')
    echo "[lab] write emulated eth0 MAC $mac to /tmp/dm/.sysmac"
    printf '%s' "$mac" >/tmp/dm/.sysmac
fi
INIT
                 chmod 755 /etc/rc.d/rc3.d/S19lab_net
                 ;;
             esac
             ;;
      esac
      case "$(cat /proc/cmdline)" in
         *labmode=web*) /bin/sh /etc/initscript lab 3 once /lab/services </dev/null >/dev/console 2>&1 & ;;
      esac
      echo '[lab] omit from volatile rc3.d: S20dm_app S51ssa_proc'
      for service in S20dm_app S51ssa_proc; do
         mv "/etc/rc.d/rc3.d/$service" "/etc/rc.d/rc3.d/disabled-$service"
      done
      exec /sbin/init 3 ;;
  *labmode=nodm*)
      echo '[lab] Omit only S20dm_app from volatile rc3.d, then exec /sbin/init 3'
      mv /etc/rc.d/rc3.d/S20dm_app /etc/rc.d/rc3.d/disabled-S20dm_app
      exec /sbin/init 3 ;;
  *labmode=noham*)
      echo '[lab] Omit only S21ham from volatile rcS.d, then exec /sbin/init 3'
      mv /etc/rc.d/rcS.d/S21ham /etc/rc.d/rcS.d/disabled-S21ham
      exec /sbin/init 3 ;;
  *labmode=init*) echo '[lab] exec /sbin/init 3'; exec /sbin/init 3 ;;
  *) echo '[lab] explicit startup using vendor environment'; exec /bin/sh /etc/initscript lab 3 once /lab/services ;;
esac
