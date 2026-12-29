#!/usr/bin/env bash
set -eu
read -r http https < <("$PY" -c 'import sys,json; p=json.load(open(sys.argv[1])); print(p["80"],p["443"])' "$O/ports.json")
pid=$(cat "$W/qemu.pid")
ss -lntp | grep -F "pid=$pid," | grep -F "127.0.0.1:$https " >/dev/null
ss -lntp | grep -F "pid=$pid," | grep -F "127.0.0.1:$http " >/dev/null
curl -V >"$O/curl-version.txt"
request() {
    name=$1; shift
    rc=0
    args=(curl -q --noproxy '*' -vsS --http1.1 -i --raw --connect-timeout 4 --max-time 10 -H 'Host: 192.168.0.1' -H 'Connection: close' "$@")
    "${args[@]}" >"$O/$name.raw" 2>"$O/$name.log" || rc=$?
    { printf '%q ' "${args[@]}"; printf '\nexit=%s\n' "$rc"; } >"$O/$name.cmd"
    echo "$name: $rc"; head -c 220 "$O/$name.raw"; tail -3 "$O/$name.log"
}
request https-check -k "https://127.0.0.1:$https/"
request https-ecdhe -k --ciphers 'ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES256-GCM-SHA384' "https://127.0.0.1:$https/"
request http-index "http://127.0.0.1:$http/cgi-bin/index.cgi"
request http-css "http://127.0.0.1:$http/css/management.css"
request https-gcm -k --ciphers 'ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES256-GCM-SHA384:AES128-GCM-SHA256:AES256-GCM-SHA384' "https://127.0.0.1:$https/"
