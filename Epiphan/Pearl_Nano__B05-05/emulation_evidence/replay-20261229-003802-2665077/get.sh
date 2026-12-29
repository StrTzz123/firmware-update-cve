#!/usr/bin/env bash
# Extra GET requests during the successful run used PID 475749 and port 45105.
set -eu
pid=$1
port=$2
owner() { ss -Hlntp "( sport = :$port )" | grep -q "pid=$pid,"; }
owner || exit 1
rc=0
curl -q --noproxy '*' --connect-timeout 4 --max-time 14 --http1.1 --raw -iv "http://127.0.0.1:$port/" >out/get-root.raw 2>out/get-root.trace || rc=$?
echo "$rc" >out/get-root.exit
if owner && grep -Fq "Location: http://127.0.0.1:$port/admin/passwords.cgi" out/get-root.raw; then
    rc=0
    curl -q --noproxy '*' --connect-timeout 4 --max-time 14 --http1.1 --raw -i -sS "http://127.0.0.1:$port/admin/passwords.cgi" >out/get-landing.raw 2>out/get-landing.stderr || rc=$?
    echo "$rc" >out/get-landing.exit
fi
