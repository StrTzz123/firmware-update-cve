#!/usr/bin/env bash
set -euo pipefail
cd "$W"
mkdir -p overlay2/lab overlay2/etc
cp "$HOME"/datasets/kernels/mipseb/modules/{mii,pcnet32}.ko overlay2/lab/
cp "$SCRIPTS"/setup overlay2/lab/
cp "$SCRIPTS"/observe2 overlay2/lab/observe
sed '1s|/bin/sh|/bin/ash|' "$SCRIPTS"/state > overlay2/lab/state
chmod 755 overlay2/lab/{setup,observe,state}
{ echo '::sysinit:/lab/setup'; cat rootfs/etc/inittab; } > overlay2/etc/inittab
{
 cat initrd.raw
 (cd rootfs; find sqfs modsqfs -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet)
 (cd overlay2; find lab etc -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet)
} | gzip -1n > malta.cpio.gz
