#!/bin/bash
set -euo pipefail
cd "$W"
# All writes here are to an ordinary unpacked tree, no host mounts or mknod.
mkdir -p "$R/lab"
cp -a parts/fs parts/fs_upd "$R/lab/"
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio_console}.ko "$R/lab/"
install -m 755 "$S/init" "$S/observe" "$R/lab/"
# Restore tar modes that umask 077 masked, on the guest copy only.
( cd "$R/lab"; tar -xpf "$W/fs" --no-same-owner; tar -xpf "$W/fs_upd" --no-same-owner )
if [ ! -e "$W/rc.params.orig" ]; then cp "$R/etc/rc.d/rc.params" "$W/rc.params.orig"; fi
sed -e 's@^\([[:space:]]*mount .* /dev/mtdblock6 /tmp/fs\)$@\1 || mount -o bind /lab/fs /tmp/fs@' \
    -e 's@^\([[:space:]]*mount .* /dev/mtdblock7 /tmp/fs_upd\)$@\1 || mount -o bind /lab/fs_upd /tmp/fs_upd@' \
    "$W/rc.params.orig" > "$R/etc/rc.d/rc.params"
diff -u "$W/rc.params.orig" "$R/etc/rc.d/rc.params" > "$O/rc.params.diff" || test "$?" = 1
sha256sum "$R/lab/fs/webspp" >> "$O/layout.txt"
( cd "$R"; find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet | gzip -1 ) > "$W/boot.cpio.gz"
