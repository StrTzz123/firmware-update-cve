#!/usr/bin/env bash
# GET / as addressed by the default LAN IP, with only a loopback TCP connection.
set -eu
D=$1
read -r _ mode port _ < "$D/run.log"
read -r _ pid < <(sed -n '2p' "$D/run.log")
[[ $mode = lan && "$port" =~ ^[0-9]+$ && "$pid" =~ ^[0-9]+$ ]]
ss -lntp "sport = :$port" | grep -F "pid=$pid," > "$D/ip-host-ss.txt"
rc=0
date -Is > "$D/ip-host.log"
curl -q --noproxy '*' -i --raw -v --http1.1 --connect-timeout 4 --max-time 25 -H 'Host: 192.168.178.1' -H 'Connection: close' "http://127.0.0.1:$port/" > "$D/ip-host.raw" 2> "$D/ip-host.stderr" || rc=$?
printf 'curl exit %s\n' "$rc" >> "$D/ip-host.log"
