#!/usr/bin/env bash
# Single additional GET / using ordinary browser Accept headers during the LAN run.
set -eu
cd "$O/lan"
port=$(python -c 'import json; print(json.load(open("ports.json"))["80"])')
pid=$(awk 'NR==2 {print $3}' run.log)
ss -lntp "( sport = :$port )" | grep -F "pid=$pid," >/dev/null
date -u > browser.time
rc=0
curl -q --noproxy '*' -sS --max-time 10 --connect-timeout 3 --http1.1 --raw -i -v -H 'Host: 192.168.1.1' -H 'Connection: close' -H 'Accept: text/html,application/xhtml+xml,*/*;q=0.8' -H 'Accept-Language: en-US,en;q=0.9' -A 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36' "http://127.0.0.1:$port/" > browser.http 2>browser.trace || rc=$?
echo "$rc" > browser.exit
