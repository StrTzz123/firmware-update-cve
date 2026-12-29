#!/bin/sh
for delay in 3 8 14 20; do
  sleep "$delay"
  echo "=== LAB SAMPLE $(cat /proc/uptime) ==="
  ls -l /proc/1/exe
  echo "[lab] httpd pid: $(pidof httpd)"
  ps | grep -v '\['
  echo "[lab] LAN IP via nvram: $(nvram get lan_ipaddr)"
  grep 'libnvram_busd.so' /proc/1/maps | head -1
  ls -l /lab/nvram_socket 2>/dev/null
  echo "[lab] HTTP enable: $(nvram get http_enable) LAN port: $(nvram get http_lanport)"
  echo "=== LAB NETSTAT ==="
  netstat -ln
  echo "=== LAB IFCONFIG ==="
  ifconfig -a
  echo "=== LAB END ==="
done
