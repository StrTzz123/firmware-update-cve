#!/bin/sh
echo "[lab] exec /data/content.cgi" >/dev/console
cd /data || exit 1
printf 'Content-Type: text/html\r\n\r\n'
exec /data/content.cgi
