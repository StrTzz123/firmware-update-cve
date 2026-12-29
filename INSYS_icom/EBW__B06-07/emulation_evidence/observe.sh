#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
for delay in 4 8 12 15 30; do
  sleep "$delay"
  echo "[LAB] snapshot"
  cat /proc/uptime
  cat /proc/mounts
  ls -l /etc/boot_env /usr/bin/https /usr/bin/stunnel /cramfs/install_cramfs
  grep -E '^(RSMALL|RLTE|NAND|QLMW|ethaddr)=' /etc/boot_env
  cat /var/web/welcome.txt
  ifconfig -a
  ps
  echo "[LAB] netstat"
  netstat -ln
  echo "[LAB] end"
done
