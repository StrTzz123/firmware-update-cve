#!/bin/sh
echo "[lab] sampler starting"
for delay in 5 13 17 20 20 20 20 20 20 20 20; do
  sleep "$delay"
  echo "==BEGIN=="
  cat /proc/uptime
  echo "==PROCESS=="
  ps
  echo "==ADDR=="
  ifconfig -a
  echo "==SOCKETS=="
  /lab/diag/ld-uClibc.so.0 --library-path /lab/diag /lab/diag/netstat -lnutp || /lab/diag/netstat -lnut || /lab/diag/netstat -an
  for t in tcp tcp6 udp udp6; do
    echo "==/proc/net/$t=="
    cat /proc/net/$t
  done
  echo "==LAN=="
  for key in lan_ipaddr lan_netmask lan_webport DBID_WEB_PORT; do
    echo "$key="$(LD_PRELOAD=/lab/nvram.so nvram_get "$key")
  done
  echo "==END=="
done
