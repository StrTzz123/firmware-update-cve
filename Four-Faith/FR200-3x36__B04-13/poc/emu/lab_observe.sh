#!/bin/sh
# Background observer. After the vendor init has settled (same timing as the Codex
# "no-button" configuration) it starts the unmodified vendor /usr/sbin/httpd from /www if
# nothing listens on TCP 80, then prints periodic guest state snapshots to the console.
sleep 14
sleep 26
if ! netstat -ln | grep -q ':80 .*LISTEN'; then
  echo '[lab] TCP/80 not listening after vendor init -> starting vendor /usr/sbin/httpd from /www'
  (cd /www && exec /usr/sbin/httpd) </dev/null >/lab/web.log 2>&1 3</dev/null 4</dev/null 5</dev/null 6</dev/null &
  sleep 3
fi
i=0
while [ $i -lt 20 ]; do
  i=$((i+1))
  echo "=== LAB SAMPLE $(cat /proc/uptime) ==="
  ls -l /proc/1/exe
  echo "[lab] httpd pid: $(pidof httpd)"
  ps | grep -v '\[' | grep -E 'httpd|telnetd|write|check_ps|resetbutton|cron'
  echo "=== LAB NETSTAT ==="
  netstat -ln | grep -E '^(tcp|udp)'
  echo "=== LAB END ==="
  sleep 30
done
