#!/usr/bin/env bash
# Repeat the supplied probe in a separate output directory to capture a live host curl.
set -u
D="$OUT/recheck"
mkdir -p "$D"
date -Is > "$D/started"
OUT="$D" bash "$BASE/out/probe.sh" &
job=$!
trap 'wait "$job" || true' EXIT
i=0
while kill -0 "$job" 2>/dev/null; do
    line=$(pgrep -a qemu-system | grep -F "$W/tmp/mvp_microvm_" | head -1)
    port=$(echo "$line" | sed -nE 's/.*hostfwd=tcp:127\.0\.0\.1:([0-9]+)-192\.168\.0\.1:80,.*/\1/p')
    if [ -n "$port" ]; then
        printf '%s\n' "$line" > "$D/argv.txt"
        ss -ltnp | grep -F "pid=${line%% *}," > "$D/ss.txt"
        i=$((i+1))
        date -Is >> "$D/times.txt"
        curl -q --noproxy '*' -sSiv --max-time 3 -H 'Host: 192.168.0.1' -H 'Connection: close' "http://127.0.0.1:$port/" > "$D/get-$i.txt" 2>&1
        status=$?
        printf 'get-%s port=%s curl_exit=%s\n' "$i" "$port" "$status" >> "$D/times.txt"
        [ "$status" = 0 ] && break
    fi
    sleep 1
done
wait "$job"
trap - EXIT
date -Is > "$D/finished"
