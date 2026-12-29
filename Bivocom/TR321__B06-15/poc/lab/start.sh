#!/bin/sh
# B06-15 lab init (rdinit=/lab/start): start the lab transcript next to the vendor system, then run the
# unmodified vendor /sbin/init as PID 1. Only the lab files under /lab are added; sbin/mtd is a logging shim.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "@@LAB rdinit: /dev/ttyS1 opened for the transcript" >/dev/ttyS1 2>&1
/bin/sh /lab/poc.sh &
exec /sbin/init
