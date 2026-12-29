#!/bin/bash
# Copy host files into the running lab guest over the lab shell (base64 chunks).
#   push_files.sh <OUTDIR> <name> <guest_dir> <host_file>...
OUT="$1"; NAME="$2"; GDIR="$3"; shift 3
{
  echo "mkdir -p $GDIR"
  for f in "$@"; do
    b=$(basename "$f")
    echo "rm -f /tmp/push.b64"
    base64 -w 3000 "$f" | while IFS= read -r line; do echo "echo '$line' >> /tmp/push.b64"; done
    echo "base64 -d /tmp/push.b64 > $GDIR/$b; rm -f /tmp/push.b64"
    echo "sha256sum $GDIR/$b"
  done
} | bash "$(dirname "$0")/lab.sh" "$OUT" "$NAME" 120
