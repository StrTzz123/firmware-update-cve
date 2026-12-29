#!/usr/bin/env bash
set -euo pipefail
cp "$OUT/clock_long/uart2000.log" "$OUT/console.log"
cp "$OUT/clock_uart/uart2000.log" "$OUT/console.original.log"
cp "$OUT/clock_net/uart2000.log" "$OUT/console.network.log"
cat "$OUT"/clock_net/ss-{20,30,40}.txt >"$OUT/netstat.txt"
cat "$OUT"/clock_net/curl-{20,30,40}.txt >"$OUT/probes.txt"
{
    for t in 20 30 40; do
        printf 't=%ss curl_exit=%s\n' "$t" "$(cat "$OUT/clock_net/curl-$t.exit")"
    done
} >"$OUT/probes.exit"
tcpdump -nn -e -tttt -r "$OUT/clock_net/lab.pcap" >"$OUT/clock_net/frames.txt" 2>"$OUT/clock_net/tcpdump.stderr"
{
    echo 'run pid QEMU_exit captured_serial_bytes trace_bytes'
    for run in malta24 pic masked clock24 clock_uart clock_bsp clock_long clock_net; do
        d="$OUT/$run"
        console="$d/console.log"
        if [ -f "$d/uart2000.log" ]; then console="$d/uart2000.log"; fi
        printf '%s %s %s %s %s\n' "$run" "$(cat "$d/pid.txt")" "$(cat "$d/exit.txt")" "$(stat -c %s "$console")" "$(stat -c %s "$d/qemu.log")"
    done
} >"$OUT/vms.txt"
