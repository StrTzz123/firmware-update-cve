#!/bin/sh
export LD_LIBRARY_PATH=/pfrm2.0/lib
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/pfrm2.0/bin
echo '[lab] internal GET / with firmware client'
openssl version
printf 'GET / HTTP/1.1\r\nHost: 192.168.0.1\r\nConnection: close\r\n\r\n' >/tmp/lab-request
openssl s_client -connect 127.0.0.1:443 -quiet -state -CAfile /var/certs/self/default/https.crt </tmp/lab-request >/tmp/lab-reply 2>/tmp/lab-ssl
rc=$?
echo "[lab] firmware s_client rc=$rc"
cat /tmp/lab-ssl
wc -c /tmp/lab-reply
echo '[lab] guest response base64 begin' >/dev/ttyS1
openssl base64 -in /tmp/lab-reply >/dev/ttyS1
echo '[lab] guest response base64 end' >/dev/ttyS1
echo '[lab] internal GET complete'
if grep -q 'URL=/scgi-bin/platform.cgi' /tmp/lab-reply; then
  echo '[lab] following the home page meta refresh (GET only)'
  printf 'GET /scgi-bin/platform.cgi HTTP/1.1\r\nHost: 192.168.0.1\r\nConnection: close\r\n\r\n' >/tmp/lab-request2
  openssl s_client -connect 127.0.0.1:443 -quiet -state -CAfile /var/certs/self/default/https.crt </tmp/lab-request2 >/tmp/lab-page 2>/tmp/lab-ssl2
  rc=$?
  echo "[lab] page s_client rc=$rc"
  cat /tmp/lab-ssl2
  wc -c /tmp/lab-page
  echo '[lab] page response base64 begin' >/dev/ttyS1
  openssl base64 -in /tmp/lab-page >/dev/ttyS1
  echo '[lab] page response base64 end' >/dev/ttyS1
  echo '[lab] page complete'
fi
