#!/bin/ash
# B08-10 lab helper (NOT vendor code). Runs from /etc/inittab after the vendor rcS.
# 1. /dev/mmcblk0p1 (the vendor kernel partition device) is aliased to the QEMU virtio disk
#    that stands in for the eMMC kernel partition.
# 2. a private procfs is mounted under /root (kept by the vendor erase step) and the
#    rootfs watcher (/lab/watch.sh) is started.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
i=0
while [ $i -lt 30 ] && [ ! -e /dev/vda ]; do sleep 1; i=$((i+1)); done
if [ -e /dev/vda ]; then
  majmin=$(cat /sys/block/vda/dev)
  maj=${majmin%%:*}; min=${majmin##*:}
  mknod /dev/mmcblk0p1 b "$maj" "$min" && echo "LAB: /dev/mmcblk0p1 -> virtual eMMC kernel partition (vda $majmin, $(( $(cat /sys/class/block/vda/size) * 512 )) bytes)"
  echo "LAB: kernel partition md5 before upgrade: $(md5sum < /dev/mmcblk0p1)"
  echo "LAB: kernel partition starts with: $(dd if=/dev/mmcblk0p1 bs=16 count=1 2>/dev/null)"
else
  echo "LAB: no /dev/vda found"
fi
mkdir -p /root/x /root/proc
mount -t proc proc /root/proc && echo "LAB: private procfs at /root/proc for the rootfs watcher"
[ -p /root/x/fifo ] || mkfifo /root/x/fifo
( /bin/ash /lab/watch.sh >/dev/console 2>&1 & )
echo "LAB: watcher started; flashsys page: $(/usr/bin/wget -q -O- --header='Authorization: Basic YWRtaW46YWRtaW4=' --header='X-Requested-With: XMLHttpRequest' http://127.0.0.1/flashsys/upgrade/main 2>/dev/null | grep -E 'SW: |HW: ' | head -2 | tr -s ' ' | tr '\n' ' ')"
echo "LAB: setup done"
