#!/usr/bin/env bash
# Unpack westermo_fw_weos_v5_8_2.zip (read-only) into <work>/{pkg,ctl,deb,sq} with conda tools only.
# usage: unpack.sh <zip> <work>
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
FW=$1; W=$2
mkdir -p "$W/pkg" "$W/ctl" "$W/deb" "$W/sq" "$W/lab"
( cd "$W/pkg" && unzip -oq "$FW" )
PKG=$W/pkg/WeOS-5.8.2/WeOS-5.8.2.pkg
ar p "$PKG" control.tar.gz | tar xzf - -C "$W/ctl"                 # ./control ./postinst
ar p "$PKG" data.tar.gz    | tar xzf - -C "$W/deb" --no-same-owner  # ./upgrade/<Coronet|Dagger>/...
for b in Dagger Coronet; do
  unsquashfs -processors 4 -no-progress -d "$W/sq/$b" "$W/deb/upgrade/$b/Standard/WeOS-$b-5.8.2.bin"
done
sha256sum "$FW" "$PKG" "$W/deb/upgrade/"*/Standard/WeOS-*.bin
