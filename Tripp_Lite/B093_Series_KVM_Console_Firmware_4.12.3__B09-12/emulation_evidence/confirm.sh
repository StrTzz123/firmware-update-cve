#!/usr/bin/env bash
set -eu
{
    date -Is
    echo '$ pgrep -a qemu-system | awk ...  # Only this run (by name or path)'
    pgrep -a qemu-system | awk -v dir="$DIR/" '/-name B09-12-lab( |,|$)/ || index($0,dir) { print; k++ } END { print "B09-12 matches:",k+0; if(k)exit 1 }'
    if [[ -e "$W" ]]; then echo "workdir exists"; exit 1; else echo "_work removed"; fi
    sha256sum -c "$O/sample.sha256"
} >"$O/cleanup.txt" 2>&1
