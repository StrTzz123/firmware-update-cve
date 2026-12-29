#!/usr/bin/env bash
# Use the same guest as the second run. Only the two mount points get empty RAM storage.
set -euo pipefail
cd "$W/rootfs"
sed -i '/^echo .*exec \/sbin\/init/i\
for d in /flash /flash2; do\
    $bb mount -t tmpfs -o size=32m tmpfs "$d" || echo "[lab] mount failed: $d"\
done\
grep " /flash" /proc/mounts' lab/init
find . -print0 | cpio --null -o --format=newc --owner=0:0 --quiet >"$W/virt.cpio"
