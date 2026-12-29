#!/bin/sh
cat /proc/uptime >/tmp/lab-rc-finished
echo "[lab] rcS reached the end of S99 scripts ($1)" >/dev/console
