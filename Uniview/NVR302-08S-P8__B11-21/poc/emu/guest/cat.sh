#!/bin/sh
# Stand-in for the vendor HAL kernel module, which exposes the product model in
# /proc/board_type on the real SoC (Hi3536C). The QEMU boot uses a stock kernel,
# so answer with the model under test (first entry of the package compat list).
[ "$1" = "/proc/board_type" ] && { echo "NVR302-08S-P8"; exit 0; }
exec /bin/cat "$@"
