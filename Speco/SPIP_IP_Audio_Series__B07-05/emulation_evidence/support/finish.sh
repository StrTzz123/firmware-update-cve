#!/usr/bin/env bash
set -euo pipefail
cd "$BASE"
{
  date -Is
  echo '$ pgrep -a qemu-system   (unrelated processes shown by PID and executable only)'
  rc=0
  tasks=$(pgrep -a qemu-system) || rc=$?
  test "$rc" -le 1
  if [ -n "$tasks" ]; then
     printf '%s\n' "$tasks" | awk -v dir="$BASE/_work/" 'index($0,dir) || index($0,"B07-05-"){ print; next } {print $1,$2,"[other task]"}'
  fi
  if printf '%s\n' "$tasks" | grep -F -e 'B07-05-' -e "$BASE/_work/"; then exit 1; fi
  echo 'No QEMU for B07-05 remains.'
  test ! -e "$BASE/_work" && test ! -L "$BASE/_work" || exit 1
  echo '_work removed.'
  sha256sum -c "$OUT/sample.sha256"
  sha256sum sample.fw
} > "$OUT/cleanup.txt" 2>&1
cat "$OUT/cleanup.txt"
