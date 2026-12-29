#!/bin/bash
# usage: make_other_bootfs.sh <output bootfs_other.bin>
# Tiny gzip'd ext2 image whose /etc/model is OTHERNAS instead of CH3HNAS (for the model-check experiments).
set -euo pipefail
out=$(readlink -m "$1"); tmp=$(mktemp -d)
trap 'rm -rf -- "${tmp:?}"' EXIT
/usr/sbin/mke2fs -q -F -t ext2 -b 1024 -I 128 -N 16 -O ^resize_inode,^dir_index "$tmp/other.img" 128 >/dev/null 2>&1
printf 'OTHERNAS\n' > "$tmp/model.txt"
cd "$tmp"   # debugfs resolves the source path of `write` relative to its working directory
/usr/sbin/debugfs -w -R 'mkdir etc' other.img >/dev/null 2>&1
/usr/sbin/debugfs -w -R 'write model.txt etc/model' other.img >/dev/null 2>&1
test "$(/usr/sbin/debugfs -R 'cat etc/model' other.img 2>/dev/null)" = OTHERNAS || { echo "etc/model missing in the image" >&2; exit 1; }
gzip -9 -n -c other.img > "$out"
ls -l "$out"
