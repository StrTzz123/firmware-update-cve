#!/bin/bash
# Verify only. Preserve other jobs' command lines by retaining only matches for this task.
set -eu
cd ~/lab_runs/B05-21
date -u
echo '$ pgrep -a qemu-system  (showing B05-21 matches only)'
procs=$(pgrep -a qemu-system || test $? = 1)
matches=$(printf '%s\n' "$procs" | grep -F -e "$PWD/" -e ' -name B05-21-' || :)
if [[ -n "$matches" ]]; then echo "$matches"; exit 1; fi
echo "B05-21 matches = 0"
echo "Unrelated QEMU processes left untouched = $(printf '%s\n' "$procs" | grep -c . || :)"
echo '$ sha256sum -c out/sample.sha256'
sha256sum -c out/sample.sha256
if [[ -e _work || -L _work ]]; then echo '_work present'; else echo '_work removed'; fi
