#!/bin/bash
set -euo pipefail
k="$HOME/datasets/kernels/mipseb"
{ qemu-system-mips --version; qemu-system-mips -machine help
  sha256sum "$k/vmlinux-4.19.0-21-4kc-malta" "$k/modules/"{mii,pcnet32}.ko
  file "$k/vmlinux-4.19.0-21-4kc-malta"
  readelf -h "$k/vmlinux-4.19.0-21-4kc-malta"
} >"$O/malta.txt"
mkdir -p "$W/addon/b14"
cp "$k/modules/"{mii,pcnet32}.ko "$W/addon/b14/"
install -m 755 "$O/guest-init.sh" "$W/addon/b14/init"
(cd "$W/addon" && printf '%s\n' b14 b14/init b14/mii.ko b14/pcnet32.ko | cpio --quiet -o -H newc --owner=0:0 >"$W/addon.cpio")
cat "$W/init.cpio" "$W/addon.cpio" | gzip -1n >"$W/malta.cpio.gz"

