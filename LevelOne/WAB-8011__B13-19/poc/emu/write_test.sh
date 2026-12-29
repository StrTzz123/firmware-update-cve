#!/bin/sh
# /lab/write_test.sh <image>: call the vendor's final flash routine on <image> (read-only for the
# emulator: there is no MTD partition, so only the bytes handed to 'mtd write' are shown).
cd /
export ARGC=1 SAVE_CONFIG=0
. /lib/functions.sh
include /lib/upgrade
echo "board=$(ar71xx_board_name) PART_NAME=$PART_NAME"
echo "md5 of image:            $(md5sum "$1" | cut -d' ' -f1)"
echo "md5 of get_image|stream: $(get_image "$1" | md5sum | cut -d' ' -f1)"
default_do_upgrade "$1"
echo "default_do_upgrade rc=$?"
