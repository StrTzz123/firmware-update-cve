#!/bin/bash
# Run from the B07-24 run directory, after the VM has exited.
set -euo pipefail
best=${1:-23-cold}
t=out/trials/$best
for pair in uart.log:console.log ss-forward.txt:netstat.txt probes.txt:probes.txt http.raw:http.raw index.raw:index.raw index.verbose:index.verbose threads.tsv:threads.tsv nic.log:nic.log monitor.txt:monitor.txt; do
    src=${pair%:*}
    if [[ -f "$t/$src" ]]; then cp "$t/$src" "out/${pair#*:}"; fi
done
grep -aE 'Accepting for service|Registered service|Started NetBIOS|DHCP_LEASE|printer ip address|AF_INET|FNS wlan|AdURI|Network Up|gmac_open|Link UP|NetClien>|IPP service installed|Waiting for IP|No IP Address' "$t/uart.log" > out/network-events.txt || :
"$HOME/.conda/envs/iotverify/bin/python" out/summary.py
sha256sum -c out/sample.sha256 > out/integrity.txt
date -Is >> out/timeline.txt
