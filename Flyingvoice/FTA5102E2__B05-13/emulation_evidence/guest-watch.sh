#!/bin/sh
echo "[lab] sampler starting"
for delay in 5 12 18 20 25; do
  sleep "$delay"
  echo "==BEGIN=="
  cat /proc/uptime
  echo "==PROCESS=="
  ps
  echo "==ADDR=="
  ifconfig -a
  echo "==SOCKETS=="
  if [ -x /lab/netstat ]; then /lab/netstat -lnutp; else busybox netstat -lnutp; fi
  for t in tcp tcp6 udp udp6; do
    echo "==/proc/net/$t=="
    cat /proc/net/$t
  done
  echo "==END=="
done
