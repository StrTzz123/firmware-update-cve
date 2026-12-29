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
  LD_LIBRARY_PATH=/lab/diag /lab/diag/netstat -lnutp || LD_LIBRARY_PATH=/lab/diag /lab/diag/netstat -lnut || LD_LIBRARY_PATH=/lab/diag /lab/diag/netstat -an
  for t in tcp tcp6 udp udp6; do
    echo "==/proc/net/$t=="
    cat /proc/net/$t
  done
  echo "==SOCKET_OWNERS=="
  for file in /proc/[0-9]*/comm; do
    read proc < "$file" || continue
    case "$proc" in
      goahead|httpd|dnsmasq|udhcpd|ipphone|snmpd|syslogd|provision|trfv|lld2d|looptask|syslog|udhcp6s|telnetd|dhcp6s)
        echo "$file $proc"
        ls -l "${file%/comm}/fd" | grep 'socket:' ;;
    esac
  done
  echo "==LAN=="
  for key in lan_ipaddr lan_netmask lan_webport DBID_WEB_PORT; do
    echo "$key="$(LD_PRELOAD=/lab/nvram.so nvram_get "$key")
  done
  echo "==END=="
done
