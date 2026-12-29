#!/usr/bin/env bash
# Extract the firmware (read-only) into a scratch directory <_work>/{unpack,rootfs}.
# Usage: unpack.sh <_work> <firmware.bin>
set -euo pipefail
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
W="$1"; FW="$2"
mkdir -p "$W/unpack" "$W/craft"
sha256sum "$FW"
tar -xf "$FW" -C "$W/unpack" --no-same-owner
# exit code 2 is expected for an unprivileged user: only /dev/console cannot be created
unsquashfs -no-progress -processors 4 -d "$W/rootfs" "$W/unpack/sysupgrade-snr-ap622-i/root" > "$W/extract.log" 2>&1 || [ $? = 2 ]
test -x "$W/rootfs/sbin/init"
ls -la "$W/unpack/sysupgrade-snr-ap622-i/"
