#!/bin/bash
# Always run in ~/lab_runs/B16-22 after return from all VM controllers.
set -eu
cd "$HOME/lab_runs/B16-22"
test "$B" = "$PWD"
test "$W" = "$PWD/_work" && test ! -L "$W" || exit 2
{
  date -Is
  sha256sum -c "$O/sample.sha256"
  echo '$ pgrep -a qemu-system  # show unrelated jobs by pid and executable only'
  (pgrep -a qemu-system || true) | awk -v n="$B/" 'index($0,n) {print; next} {print $1,$2,"[unrelated, arguments omitted]"}'
  if pgrep -a qemu-system | grep -F "$B/"; then
    echo 'Task VM still present. Retaining _work.'
    exit 1
  fi
  echo 'VMs referencing this run directory: 0'
  if test -d "$W"; then
    rm -rf -- "$W"
  fi
  test ! -e "$W" && echo '_work removed'
  sha256sum -c "$O/sample.sha256"
  date -Is
} > "$O/cleanup.txt" 2>&1
