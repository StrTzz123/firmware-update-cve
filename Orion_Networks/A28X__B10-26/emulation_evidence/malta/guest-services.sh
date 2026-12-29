#!/bin/sh
mkdir -p /tmp/vsd/0 /tmp/vsd_common /var/run /var/log
/etc/rc.d/init.d/httpd start
while :; do sleep 30; done
