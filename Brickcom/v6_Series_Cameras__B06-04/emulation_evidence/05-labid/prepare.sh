#!/usr/bin/env bash
set -eu
bash "$RUN/out/04-board/prepare.sh" "$1"
sed -i 's/|product_name|/|product_name|cam_sn|/; s/product_name=FB-200Ne bootdelay/product_name=FB-200Ne cam_sn=LABB06040001 bootdelay/' "$1/camera_bin/bin/fw_printenv"
