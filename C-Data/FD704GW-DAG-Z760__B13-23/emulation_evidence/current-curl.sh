#!/bin/bash
set -eu
source "$HOME/lab_runs/B13-23/out/env.sh"
cd "$OUT/$1"
read -r pid port < <("$PY" -c 'import json; j=json.load(open("run.json"));print(j["pid"],j["port"])')
grep -aqF "$W/" "/proc/$pid/cmdline" || exit 1
ss -ltnp "sport = :$port" > early.ss.txt
grep -q "pid=$pid," early.ss.txt || exit 1
rc=0
date -Is > early.time
curl -q --noproxy '*' -sv --raw -i --connect-timeout 3 --max-time 6 -H 'Host: 192.168.0.1' -H 'Connection: close' "http://127.0.0.1:$port/" >early.curl.raw 2>early.curl.log || rc=$?
echo "$rc" > early.curl.exit
