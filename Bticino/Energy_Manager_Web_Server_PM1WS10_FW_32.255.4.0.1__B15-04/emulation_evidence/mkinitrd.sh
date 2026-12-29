#!/bin/bash
set -eu -o pipefail
cp "$OUT/guest-init.sh" "$R/init"
chmod 755 "$R/init"
(cd "$R"; find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0) > "$WORK/guest.cpio"
ls -lh "$WORK/guest.cpio"
