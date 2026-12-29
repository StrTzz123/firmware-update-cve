#!/bin/bash
set -eu
# For the diagnostic repeat only. Add status output around the existing initd invocation.
mkdir -p "$W/observe/etc"
sed '/^initd$/i echo "=== rc starting initd ==="
     /^initd$/a echo "=== rc initd exit=$? ==="
     /^swctrl \&$/a echo "=== rc launched swctrl ==="' "$W/rootfs/etc/rc" >"$W/observe/etc/rc"
chmod 755 "$W/observe/etc/rc"
diff -u --label etc/rc --label etc/rc-observed "$W/rootfs/etc/rc" "$W/observe/etc/rc" >"$O/check/rc.diff" || test $? = 1
(cd "$W/observe" && printf 'etc/rc\n' | cpio -o -H newc --owner=0:0) >"$W/observe.cpio"
cat "$W/initrd" "$W/add.cpio" "$W/observe.cpio" | gzip -1n >"$W/firmware.gz"
