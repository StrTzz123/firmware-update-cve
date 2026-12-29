#!/usr/bin/env bash
set -eu
bash "$RUN/out/02-network/prepare.sh" "$1"
mkdir -p "$1/mnt/backup" "$1/lab/vendor"
ln -s /camera_bin/bin/fw_env "$1/lab/vendor/fw_printenv"
test -L "$1/camera_bin/bin/fw_printenv"
unlink "$1/camera_bin/bin/fw_printenv"
install -m755 "$RUN/out/03-profile/fw_printenv" "$1/camera_bin/bin/fw_printenv"
