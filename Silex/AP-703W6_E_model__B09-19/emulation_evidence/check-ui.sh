#!/usr/bin/env bash
set -eu
d=$1
hp=$(cat "$d/host_port")
pid=$(cat _work/vm.pid)
[[ "$hp" =~ ^[0-9]+$ && "$pid" =~ ^[0-9]+$ ]]
ss -lntp "sport = :$hp" | grep -q "pid=$pid,"
grep -Fq '/login.htm?lang=eng' "$d/probes.txt" || exit 0
for page in 'login.htm?lang=eng' 'css/main.css' 'main.js?lang=eng' 'css/login.css'; do
  if [[ "$page" = css/login.css ]] && ! grep -Fq /css/login.css "$d/login.htm.http"; then continue; fi
  label=${page##*/}
  label=${label%%\?*}
  curl -q --noproxy '*' --http1.1 -H 'Connection: close' -sS -i -v --connect-timeout 3 -m 12 "http://127.0.0.1:$hp/$page" > "$d/$label.http" 2> "$d/$label.stderr" && code=0 || code=$?
  echo "$code" > "$d/$label.exit"
done
