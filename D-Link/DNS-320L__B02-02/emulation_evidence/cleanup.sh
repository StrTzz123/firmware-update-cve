#!/usr/bin/env bash
set -eu
umask 077
cd "$HOME/lab_runs/B02-02"
sha256sum sample.fw >out/sample.after.sha256
{
 date -Is
 sha256sum -c out/sample.before.sha256
 cmp out/sample.before.sha256 out/sample.after.sha256
 test ! -e _work
 echo '_work absent'
 echo 'pgrep -a qemu-system (only B02-02 arguments retained)'
 results=$(pgrep -a qemu-system || true)
 if printf '%s\n' "$results" | grep -F "$PWD/"; then echo 'B02-02 VM still present'; exit 1; fi
 echo '0 matches for this run directory. Unrelated command lines omitted.'
 echo 'PIDs from the harness and three manual runs'
 for pid in 4041565 810593 1911230 2985635; do
  if printf '%s\n' "$results" | grep -q "^$pid "; then
    echo "$pid now belongs to another invocation outside B02-02"
  else
    echo "$pid absent from qemu-system list"
  fi
 done
} >out/cleanup.txt 2>&1
