#!/bin/bash
set -eu
. "$HOME/lab_runs/B10-27/out/env.sh"
python out/expand.py >> "$OUT/layout.txt"
{
  for f in _work/images/*; do echo "$f"; file "$f"; readelf -h "$f" 2>&1 || :; head -c 256 "$f" | od -Ax -tx1z; tail -c 64 "$f" | od -Ax -tx1z; strings -t x -n 7 "$f" | grep -iE 'VxWorks|MIPS|BCM[0-9]{4}|RTL[89][0-9]{3}|Realtek|BROADCOM|ISCOM2100|MALTA|UART|Bootrom|R[34]000|R[45]K' | head -n 38; done
} >> "$OUT/layout.txt"
bash out/details.sh
