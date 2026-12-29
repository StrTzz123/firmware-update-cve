#!/usr/bin/env bash
set -eu
cd "$W"
base=https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.21/releases/aarch64/netboot
for f in vmlinuz-virt initramfs-virt; do
 echo "$base/$f"
 curl -q -fsSL --max-time 90 --retry 2 "$base/$f" -o "$f"
 file "$f"
 sha256sum "$f"
done
gzip -dc initramfs-virt | cpio -it >"$O/alpine-list.txt"
