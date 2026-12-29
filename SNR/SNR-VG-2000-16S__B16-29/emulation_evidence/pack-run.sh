#!/bin/bash
set -euo pipefail
cd "$LAB"
mkdir -p "out/$1"
( cd _work/guest && find . -print0 | LC_ALL=C sort -z | cpio --null --owner=0:0 -o -H newc 2>"$LAB/out/$1/cpio.log" | gzip -1n ) > _work/guest.cpio.gz
sha256sum _work/guest.cpio.gz > "out/$1/initrd.sha256"
"$HOME/.conda/envs/iotverify/bin/python" out/run-vm.py "$1"
