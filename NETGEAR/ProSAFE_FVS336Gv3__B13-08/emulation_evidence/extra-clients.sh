#!/bin/bash
# Run only with the live QEMU forward selected by run.py. No redirects followed.
set -eu
d=$1
port=$2
rc=0
wget --no-config --no-hsts --no-proxy --no-check-certificate --max-redirect=0 --header='Host: 192.168.0.1' --save-headers --timeout=5 --tries=1 --output-document=- "https://127.0.0.1:$port/" >"$d/wget-https.raw" 2>"$d/wget-https.stderr" || rc=$?
echo "$rc" >"$d/wget-https.exit"
rc=0
printf 'GET / HTTP/1.0\r\nHost: 192.168.0.1\r\nConnection: close\r\n\r\n' | timeout 6 /usr/bin/openssl s_client -brief -connect "127.0.0.1:$port" >"$d/sclient.raw" 2>"$d/sclient.stderr" || rc=$?
echo "$rc" >"$d/sclient.exit"
