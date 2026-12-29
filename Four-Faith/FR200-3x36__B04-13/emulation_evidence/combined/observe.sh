#!/bin/sh
for delay in 14 15 10 16; do
  sleep "$delay"
  if [ "$delay" = 15 ] && ! netstat -ln | grep -q ':80 .*LISTEN'; then
    echo '[lab] Attempting ordinary vendor web launch without extra flags'
    mkdir -p /lab/trace
    mount -t tracefs tracefs /lab/trace
    T=/lab/trace
    echo 0 > "$T/tracing_on"
    echo > "$T/trace"
    for event in socket bind listen accept accept4 close dup2; do
      for kind in enter exit; do
        file="$T/events/syscalls/sys_${kind}_$event/enable"
        [ -e "$file" ] && echo 1 > "$file"
      done
    done
    echo 1 > "$T/tracing_on"
    (cd /www && exec /usr/sbin/httpd) </dev/null >/lab/httpd.log 2>&1 &
    sleep 3
    echo 0 > "$T/tracing_on"
    grep 'httpd-' "$T/trace" | tail -70
    echo '[lab] httpd log'
    head -c 512 /lab/httpd.log
    echo
  fi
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
