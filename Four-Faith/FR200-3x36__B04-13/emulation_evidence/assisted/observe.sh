#!/bin/sh
for delay in 12 25 9 15; do
  sleep "$delay"
  if [ "$delay" = 9 ] && ! netstat -ln | grep -q ':80 .*LISTEN'; then
    echo '[lab] No TCP/80. Running vendor httpd from /www with port 80.'
    (cd /www && exec /usr/sbin/httpd -p 80) >/lab/httpd.log 2>&1 &
    sleep 4
  fi
  if [ -e /lab/httpd.log ]; then echo '[lab] httpd output'; head -c 512 /lab/httpd.log; echo; fi
  echo "=== LAB SAMPLE $(cat /proc/uptime) ==="
  ls -l /proc/1/exe
  echo "[lab] httpd pid: $(pidof httpd)"
  for p in $(pidof httpd); do grep -E '^(Name|State|Pid|PPid):' /proc/$p/status; ls -l /proc/$p/exe; done
  ps | grep -v '\['
  echo "[lab] lan_ifname=$(nvram get lan_ifname)"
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
