#!/bin/bash
source "$HOME/lab_runs/B09-29/out/verify/env.sh"
cd "$W"
cp root.ext2 observe.ext2
install -m 755 "${1:-$S/guest-init}" verify-init
debugfs -w -R 'write verify-init /verify-init' observe.ext2
debugfs -R 'stat /verify-init' observe.ext2
debugfs -R 'cat /verify-init' observe.ext2 | cmp - verify-init
gzip -1c observe.ext2 > observe.gz
