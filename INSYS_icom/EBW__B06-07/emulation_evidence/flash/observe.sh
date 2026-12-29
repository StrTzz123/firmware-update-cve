#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
for delay in 4 8 12 15 30; do
  sleep "$delay"
  echo "[LAB] snapshot"
  cat /proc/uptime
  cat /proc/mounts
  ifconfig -a
  ps
  echo "[LAB] netstat"
  netstat -ln
  echo "[LAB] end"
done
