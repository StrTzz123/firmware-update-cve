#!/bin/sh
# Runs INSIDE a loopback-only network namespace:
#   unshare -Urn sh <this script> <report_dir> <initramfs.cpio.gz> <docroot> <out_dir> [timeout]
# Starts the stand-in cloud (fake_cloud.py, port 80 on loopback) and the VM. With only
# "lo" in the namespace the guest can reach the stand-in and nothing else.
set -eu
R=$1; INITRD=$2; DOCROOT=$3; OUT=$4; LIMIT=${5:-330}
PY=$HOME/.conda/envs/iotverify/bin/python
ip link set lo up
"$PY" -I "$R/poc/emu/fake_cloud.py" "$DOCROOT" 80 "$OUT/cloud_requests.log" &
SRV=$!
trap 'kill $SRV 2>/dev/null || :' EXIT
sleep 1
"$PY" -I "$R/poc/emu/run_vm.py" "$INITRD" "$OUT" "$LIMIT" --net
