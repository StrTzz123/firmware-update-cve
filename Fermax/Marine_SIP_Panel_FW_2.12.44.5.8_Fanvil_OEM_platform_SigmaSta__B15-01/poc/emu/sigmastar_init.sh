#!/bin/sh
echo '[B15-01] virtio, preassembled /config and /customer, memory-only /userdata'
mount -t tmpfs tmpfs /userdata
mkdir -p /dev/pts /userdata/cfg /userdata/vdsp /userdata/etc/default/data /userdata/etc/user/data
mkdir -p /userdata/etc/default/cert/client/custom
mkdir -p /var/log
touch /var/log/udhcpc
mkdir -p /var/run
mkdir -p /nvdata/etc/

mkdir -p /dev/pts
mount -t devpts devpts /dev/pts
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/config
export LD_LIBRARY_PATH=/customer/lib:/customer/lib/mediastreamer:/customer/lib/mediastreamer/plugins:/lib
if [ -e /customer/demo.sh ]; then
    /customer/demo.sh
fi;
