#!/bin/bash
set -e
source "$HOME/lab_runs/B08-19/out/environment.sh"
sha256sum -c out/sample.sha256
HOME="$BASE/_work/home" binwalk sample.fw >out/binwalk.txt 2>&1
unsquashfs -processors 2 -no-progress -o 2643400 -d _work/rootfs sample.fw >out/unpack.log 2>&1
bash out/layout.sh
