#!/usr/bin/env bash
set -eu
cd "$BASE"
{
    date -u
    sha256sum -c "$OUT/sample.sha256"
    test ! -e "$WORK"
    echo '_work absent'
    echo 'pgrep -a qemu-system (PID and executable only for unrelated workloads)'
    pgrep -a qemu-system | awk '{print $1,$2}'
    echo 'Run PID checks'
    for pidfile in "$OUT"/*/pid.txt; do
        [ -f "$pidfile" ] || continue
        pid=$(cat "$pidfile")
        if pgrep -a qemu-system | awk -v p="$pid" '$1==p{matched=1} END{exit !matched}'; then
            echo "STILL PRESENT $pid"; exit 1
        fi
        echo "absent $pid"
    done
    if [ -f "$OUT/clock_net/host_port.txt" ]; then
        port=$(cat "$OUT/clock_net/host_port.txt")
        echo "ss -lntp sport = :$port (after QEMU exit)"
        ss -lntp "sport = :$port"
    fi
} >"$OUT/cleanup.txt" 2>&1
