#!/usr/bin/env bash
# Executed inside B02-23 on the SSH host while the final guest is up.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
hostport=$(sed -nE 's/.*hostfwd=tcp:127.0.0.1:([0-9]+)-192.168.0.99:80,.*/\1/p' ./qemu.log)
pid=$(sed -n 's/^pid=//p' ./qemu.log)
[[ -n "$hostport" && -n "$pid" ]]
ss -ltnp sport = ":$hostport" | grep -F "pid=$pid,"
grep -q '^Location: http://192.168.0.99/login.asp' ./http-80.raw
rc=0
curl -q --noproxy '*' --connect-timeout 2 --max-time 5 -sSiv --http1.1 -H 'Host: 192.168.0.99' -H 'Connection: close' "http://127.0.0.1:$hostport/login.asp" >./login.raw 2>./curl-login.log || rc=$?
echo "$rc" >./login.exit
