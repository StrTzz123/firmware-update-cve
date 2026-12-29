#!/usr/bin/env bash
# Fetch only the configured local homepage once during the diagnostics run.
set -eu
cd "$O/diagnostics"
port=$(python -c 'import json; print(json.load(open("ports.json"))["80"])')
pid=$(awk 'NR==2 {print $3}' run.log)
ss -lntp "( sport = :$port )" | grep -F "pid=$pid," >/dev/null
date -u > index.time
rc=0
curl -q --noproxy '*' -sS --max-time 10 --connect-timeout 3 --http1.1 --raw -i -v -H 'Host: 192.168.1.1' -H 'Connection: close' "http://127.0.0.1:$port/index.htm" > index.http 2>index.trace || rc=$?
echo "$rc" > index.exit
