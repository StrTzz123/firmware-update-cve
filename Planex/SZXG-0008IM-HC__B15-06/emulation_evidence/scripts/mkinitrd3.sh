#!/usr/bin/env bash
set -euo pipefail
cd "$W"
export GOPATH="$W/go" GOCACHE="$W/cache/go" XDG_CONFIG_HOME="$W/config" GOTELEMETRY=off CGO_ENABLED=0 GOOS=linux GOARCH=mips GOMIPS=softfloat GOPROXY=off GOWORK=off
mkdir -p overlay3/lab
rm -f overlay3/lab/preexpanded overlay3/lab/extended
if [[ "${1:-03}" == 05 ]]; then touch overlay3/lab/extended; fi
if [[ "${1:-03}" != "03" ]]; then touch overlay3/lab/preexpanded; fi
cp "$HOME"/datasets/kernels/mipseb/modules/{mii,pcnet32}.ko overlay3/lab/
go build -trimpath -ldflags="-s -w" -o overlay3/lab/agent "$SCRIPTS/guest.go"
cp -a rootfs/{sqfs,modsqfs} overlay3/lab/
{
 cat initrd.raw
 (cd overlay3; find lab -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet)
} | gzip -1n > malta.cpio.gz
