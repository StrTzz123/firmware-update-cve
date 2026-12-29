#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B09-25"
out=$PWD/out
cd _work
mkdir -p overlay/lab
install -m 755 "$out/start" "$out/observe" overlay/lab/
( cd overlay && printf '%s\n' lab lab/start lab/observe | cpio --quiet -o -H newc --owner=0:0 > ../extra.cpio )
for rev in R1 R2; do
    cat "$rev/root.cpio" extra.cpio > "$rev/observe.cpio"
    sha256sum "$rev/root.cpio" "$rev/observe.cpio"
done
