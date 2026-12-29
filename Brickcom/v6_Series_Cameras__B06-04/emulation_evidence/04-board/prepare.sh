#!/usr/bin/env bash
set -eu
bash "$RUN/out/03-profile/prepare.sh" "$1"
install -m755 "$RUN/out/04-board/fw_printenv" "$1/camera_bin/bin/fw_printenv"
install -m644 "$RUN/_work/Brickcom.cab" "$1/mnt/mtd/Activex.cab"
install -m644 "$RUN/_work/Activex.cfg" "$1/mnt/mtd/Activex.cfg"
