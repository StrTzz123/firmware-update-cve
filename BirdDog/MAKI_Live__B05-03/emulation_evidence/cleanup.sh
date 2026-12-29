#!/bin/bash
set -eu
cd "$HOME/lab_runs/B05-03"
root=$PWD
if [ -n "${B05_REPLAY:-}" ]; then
    [[ "$B05_REPLAY" =~ ^run\.[a-zA-Z0-9]{6}$ ]] || exit 1
    cd "out/$B05_REPLAY"
    test "$(pwd -P)" = "$root/out/$B05_REPLAY"
fi
test ! -L _work
{
  date -u
  echo 'pgrep -a qemu-system (only pid and executable for unrelated jobs)'
  pslist=$(pgrep -a qemu-system || true)
  printf '%s\n' "$pslist" | awk 'NF>1{print $1,$2}' >out/qemu-after.txt
  cat out/qemu-after.txt
  if printf '%s\n' "$pslist" | grep -F -e "$root/" -e 'B05-03-'; then
    echo 'B05-03 QEMU VM still present. Preserving temporary files.'
    exit 1
  fi
  echo 'B05-03 matching QEMU processes: 0'
  sha256sum -c out/sample.sha256
  rm -rf -- "$PWD/_work"
  test ! -e _work
  echo '_work removed'
  date -u
} >out/cleanup.txt
cat out/cleanup.txt
