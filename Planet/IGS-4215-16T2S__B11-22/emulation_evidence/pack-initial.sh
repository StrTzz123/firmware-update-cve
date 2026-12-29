#!/bin/bash
set -eu -o pipefail
cd "$W/rootfs"
mkdir -p lab
cp "$HOME"/datasets/kernels/mipseb/modules/{mii,pcnet32}.ko lab/
GOOS=linux GOARCH=mips GOMIPS=softfloat CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o lab/util "$O/guest.go"
cp "$O/first.sh" "$O/watch.sh" lab/
chmod 755 lab/*.sh
# Original newc includes /dev. Append expanded image trees and small test helper.
find sqfs modsqfs lab -print0 | LC_ALL=C sort -z | cpio -o -0 -H newc --owner=0:0 >"$W/add.cpio"
cat "$W/initrd" "$W/add.cpio" | gzip -1n >"$W/firmware.gz"
