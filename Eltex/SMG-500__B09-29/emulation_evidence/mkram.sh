#!/bin/bash
set -euo pipefail
cd "$W"
cp ramdisk observed.ext2
chmod 700 "$1"
debugfs -w -R "write $1 /lab-init" observed.ext2
debugfs -R 'stat /lab-init' observed.ext2
gzip -1 -c observed.ext2 >observed.gz

