#!/usr/bin/env bash
set -eu
ulimit -c 0
python "out/$1.py" "$2" >"out/$2-run.log" 2>&1 || { cat "out/$2-run.log"; head -20 "out/$2/trace.log"; exit 1; }
cat "out/$2-run.log"
cd "out/$2"
head -10 trace.log
wc -c *.log
grep -aE 'failed|Failed|Abort|IFAR|DFAR|Exception' trace.log | head -10
if [[ -f kernel.log ]]; then tail -30 kernel.log | tr '\0' '?' | cut -c1-160; fi
if [[ -f uart.log ]]; then tail -c 420 uart.log | tr '\0' '?'; fi
