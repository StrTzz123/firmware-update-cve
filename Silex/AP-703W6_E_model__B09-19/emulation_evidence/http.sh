#!/usr/bin/env bash
set -eu
target=$1
prefix=${2:-}
hp=$(cat "$target/host_port")
pid=$(cat _work/vm.pid)
[[ "$hp" =~ ^[0-9]+$ && "$pid" =~ ^[0-9]+$ ]]
ss -lntp "sport = :$hp" >"$target/${prefix}host-ss.txt"
grep -q "pid=$pid," "$target/${prefix}host-ss.txt"
curl -q --noproxy '*' --http1.1 -H 'Connection: close' -sS -i -v --connect-timeout 3 -m 12 "http://127.0.0.1:$hp/" >"$target/${prefix}probes.txt" 2>"$target/${prefix}curl.stderr" && code=0 || code=$?
echo "$code" >"$target/${prefix}curl.exit"
