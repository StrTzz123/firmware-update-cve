#!/usr/bin/env bash
set -euo pipefail
cd "$W"
mkdir -p overlay/lab
cp "$HOME"/datasets/kernels/mipseb/modules/{mii,pcnet32}.ko overlay/lab/
cp "$SCRIPTS"/{lab-init,observe,state} overlay/lab/
chmod 755 overlay/lab/{lab-init,observe,state}
{
 cat initrd.raw
 (cd rootfs; find sqfs modsqfs -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet)
 (cd overlay; find lab -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet)
} | gzip -1n > malta.cpio.gz
