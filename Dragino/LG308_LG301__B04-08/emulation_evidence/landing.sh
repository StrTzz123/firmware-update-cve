#!/usr/bin/env bash
# Follow the HTML refresh destination only when advertised by this guest.
set -eu
source "$HOME/lab_runs/B04-08/out/env.sh"
d="$OUT/$1"
grep -qF 'URL=/cgi-bin/home.has' "$d/http-2.raw" || exit 0
port=$(sed -nE 's/.*hostfwd=tcp:127\.0\.0\.1:([0-9]+)-10\.130\.1\.1:80.*/\1/p' "$d/qemu.txt")
test -n "$port"
pgrep -a qemu-system | grep -F "$d/console.log" | grep -qF "127.0.0.1:$port-10.130.1.1:80"
args=(/usr/bin/curl -q --noproxy '*' --http1.1 -i -sS --connect-timeout 2 --max-time 8 -H 'Host: 10.130.1.1' -H 'Connection: close' "http://127.0.0.1:$port/cgi-bin/home.has")
{
    date -u
    printf '$ '; printf '%q ' "${args[@]}"; echo
    rc=0
    "${args[@]}" >"$d/landing.raw" 2>"$d/landing.stderr" || rc=$?
    cat "$d/landing.raw" "$d/landing.stderr"
    printf '\n[exit %s]\n' "$rc"
} >"$d/landing.txt"
