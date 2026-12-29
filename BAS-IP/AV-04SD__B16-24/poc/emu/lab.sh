#!/bin/bash
# Send a shell script to the lab shell of the running VM and print the transcript.
#   lab.sh <OUTDIR> <name> <timeout_sec>   (script text on stdin)
OUT="$1"; NAME="$2"; TMO="${3:-60}"
mkdir -p "$OUT/queue"
f="$OUT/queue/$NAME.cmd"
( echo "# timeout=$TMO"; cat ) > "$f.tmp" && mv "$f.tmp" "$f"
for i in $(seq 1 $((TMO + 30))); do
    [[ -s "$OUT/queue/$NAME.out" || -f "$OUT/queue/$NAME.out" ]] && break
    sleep 0.5
done
if [[ -f "$OUT/queue/$NAME.out" ]]; then cat "$OUT/queue/$NAME.out"; else echo "[lab.sh] no output file for $NAME"; fi
