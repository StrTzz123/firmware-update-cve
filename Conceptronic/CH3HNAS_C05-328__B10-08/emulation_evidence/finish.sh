#!/bin/bash
# Run only on the fresh staging directory created for this invocation.
set -eu
source "$HOME/lab_runs/B10-08/out/env.sh"
{
    date -Is
    echo 'pgrep -a qemu-system (non-project arguments omitted)'
    (pgrep -a qemu-system || :) | awk -v p="$B/" 'index($0,p) || index($0,"-name B10-08-") {print; found++;next} {print $1,$2,"[unrelated]"} END {if(found) exit 1;print "No B10-08 QEMU processes"}'
    for f in "$O"/{probe-qemu,original,stock/vm,vm}.pid.txt; do
        [[ -f "$f" ]] || continue
        n=$(cat "$f")
        if pgrep -a qemu-system | awk -v pid="$n" '$1==pid{found++} END {exit !found}'; then
            echo "PID $n is in use by QEMU, inspect before cleanup"; exit 1
        fi
        echo "$n no longer a QEMU process"
    done
    sha256sum sample.fw >"$O/sample.after.sha256"
    sha256sum -c "$O/sample.before.sha256"
    cmp "$O/sample.before.sha256" "$O/sample.after.sha256"
    test "$W" = "$HOME/lab_runs/B10-08/_work"
    test ! -L "$W"
    rm -rf -- "$W"
    test ! -e "$W"
    echo '_work/ removed'
    date -Is
} >"$O/cleanup.txt" 2>&1
cat "$O/cleanup.txt"
