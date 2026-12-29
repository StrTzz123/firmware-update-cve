#!/usr/bin/env bash
# Read-only compatibility check of the two HTML entry pages. No redirects, login or upload.
set -eu
cd "$OUT/full"
p=$(python -c "import json;print(json.load(open('ports.json'))['80'])")
q=$(python -c "import json;print(json.load(open('ports.json'))['443'])")
test -s "$BASE/_work/vm.pid"
pid=$(cat "$BASE/_work/vm.pid")
tr '\0' '\n' <"/proc/$pid/cmdline" | grep -Fxq "$BASE/_work/boot-full.cpio.gz"
: >ui.txt
capture() {
    local t="$1" rc=0
    shift
    local args=(curl -q --noproxy '*' --http1.1 -isS --raw --connect-timeout 3 --max-time 8 -H 'Host: 192.168.1.1' -H 'Connection: close' "$@")
    { date -Is; printf '%q ' "${args[@]}"; echo; } >>ui.txt
    "${args[@]}" >"$t.raw" 2>"$t.stderr" || rc=$?
    cat "$t.raw" "$t.stderr" >>ui.txt
    printf '\n[curl exit %s]\n' "$rc" >>ui.txt
    head -c 320 "$t.raw"
}
capture wire-http "http://127.0.0.1:$p/"
capture wire-https --insecure "https://127.0.0.1:$q/"
capture update-page --insecure "https://127.0.0.1:$q/fwupdate.html"

