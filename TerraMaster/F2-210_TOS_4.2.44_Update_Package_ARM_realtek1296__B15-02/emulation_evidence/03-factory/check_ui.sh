#!/bin/bash
# Follow the two same-origin page loads referenced by the TOS landing page.
set -eu
cd "$1"
test -s http.raw && grep -aqF 'TOS Loading' http.raw || exit 0
port=$(sed -nE 's/.*hostfwd=tcp:127\.0\.0\.1:([0-9]+)-10\.0\.2\.15:8181.*/\1/p' qemu.cmd)
[[ $port =~ ^[0-9]+$ ]] || exit 1
get_page() {
    local dst=$1 path=$2 rc=0
    local cmd=(curl -q --noproxy '*' -sS --http1.1 --raw -i --connect-timeout 2 --max-time 8 -H 'Connection: close' "http://127.0.0.1:$port$path")
    printf '%q ' "${cmd[@]}" >>ui-probes.txt
    printf '\n' >>ui-probes.txt
    "${cmd[@]}" >"$dst.raw" 2>"$dst.stderr" || rc=$?
    cat "$dst.raw" "$dst.stderr" >>ui-probes.txt
    printf '\n[exit=%s]\n' "$rc" >>ui-probes.txt
    head -n1 "$dst.raw"
}
grep -aqF '/databack/complete' http.raw && get_page complete /databack/complete
if grep -aqE '^HTTP/1\.[01] 200 ' complete.raw && grep -aqF '/Enter.php' http.raw; then
    get_page enter /Enter.php
fi
if [ -s enter.raw ] && grep -aiqE '^Location: /wizard/[[:space:]]*$' enter.raw; then
    get_page wizard /wizard/
fi
