#!/bin/bash
set -eu
source "$HOME/lab_runs/B13-23/out/env.sh"
pid=$(awk 'NR==1{print $2}' "$OUT/boot.qemu.txt")
pf=$(sed -nE 's/.*hostfwd=tcp:127\.0\.0\.1:([0-9]+)-[0-9.]+:80,.*/\1/p' "$OUT/boot.qemu.txt")
test -n "$pf" && grep -aqF "$W/" "/proc/$pid/cmdline" || exit 1
ss -ltnp "sport = :$pf" > "$OUT/boot.ss.txt"
grep -q "pid=$pid," "$OUT/boot.ss.txt" || exit 1
rc=0
curl -q --noproxy '*' -sv --raw -i --connect-timeout 3 --max-time 6 -H 'Host: 192.168.0.1' -H 'Connection: close' "http://127.0.0.1:$pf/" >"$OUT/boot.curl.raw" 2>"$OUT/boot.curl.log" || rc=$?
echo "$rc" > "$OUT/boot.curl.exit"
