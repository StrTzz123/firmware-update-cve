#!/usr/bin/env bash
set -euo pipefail
cd "$W"
files=()
for name in llc stp mrp garp 8021q bridge; do
   p=$(grep "/$name.ko$" "$O/module-list.txt")
   files+=("${p#squashfs-root/}")
done
unsquashfs -p 3 -d network-modules modloop-virt "${files[@]}"
for f in "${files[@]}"; do cp "network-modules/$f" extras/lab/; done
