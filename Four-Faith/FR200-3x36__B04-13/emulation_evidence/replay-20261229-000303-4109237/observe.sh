#!/bin/sh
for delay in 14 26 7 10 6; do
  sleep "$delay"
  if [ "$delay" = 26 ] && ! netstat -ln | grep -q ':80 .*LISTEN'; then
    echo '[lab] After init, /www and httpd, with stdio and auxiliary file descriptors open'
    (cd /www && exec /usr/sbin/httpd) </dev/null >/lab/web.log 2>&1 3</dev/null 4</dev/null 5</dev/null 6</dev/null &
    sleep 3
  fi
  if [ -f /lab/web.log ]; then echo '[lab] web log'; head -c 500 /lab/web.log; echo; fi
  echo "=== LAB SAMPLE $(cat /proc/uptime) ==="
  ls -l /proc/1/exe
  echo "[lab] httpd pid: $(pidof httpd)"
  for p in $(pidof httpd); do grep -E '^(Name|State|Pid|PPid):' /proc/$p/status; ls -l /proc/$p/exe; awk '{print "exit_code=" $52}' /proc/$p/stat; done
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
