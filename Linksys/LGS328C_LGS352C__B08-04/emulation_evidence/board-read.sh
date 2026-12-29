#!/bin/sh
case "$1" in
    magic_number) echo 'magic_number=0x60412020';;
    ethaddr) echo 'ethaddr=52:54:00:08:04:01';;
    *) exec /lab/vendor/fw_printenv "$@";;
esac
