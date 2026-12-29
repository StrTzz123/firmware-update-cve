#!/bin/sh
# flash.sh - lab-only: create the file-backed fake NAND that mtdfake.so presents to the
# unmodified vendor updater, then restart the vendor httpd with the shim preloaded.
# Nothing in /webroot, lib/libota.so or the CGI is modified.
echo "[LAB] flash.sh: file-backed fake NAND in /dev (tmpfs)"
cp /lab/parttable.bin /dev/mtd0                     # partition table (568 bytes)
for i in 6 7; do dd if=/dev/zero bs=131072 count=2 | tr '\000' '\377' > /dev/mtd$i; done
dd if=/dev/zero bs=131072 count=16 | tr '\000' '\377' > /dev/mtd1
for i in 2 3; do dd if=/dev/zero bs=131072 count=32 | tr '\000' '\377' > /dev/mtd$i; done
dd if=/dev/zero bs=131072 count=320 | tr '\000' '\377' > /dev/mtd4
cp /dev/mtd4 /dev/mtd5
ls -l /dev/mtd[0-7] | grep -v '^c'
killall httpd 2>/dev/null
sleep 1
LD_PRELOAD=/lab/mtdfake.so httpd -h /webroot -p 8080 &
sleep 2
ps | grep '[h]ttpd'
echo "[LAB] flash.sh done: vendor httpd restarted with LD_PRELOAD=/lab/mtdfake.so"
