#!/bin/sh
# /lab/check.sh <image>...: run the vendor's own gate (sbin/sysupgrade -> platform_check_image ->
# lib/upgrade/platform.sh:73 -> platform_check_image_ap135, lib/upgrade/ap135.sh:73) on each file.
cd /
export ARGC=1 VERBOSE=1
. /lib/functions.sh
include /lib/upgrade
echo "board=$(ar71xx_board_name) CI_BLKSZ=$CI_BLKSZ PART_NAME=$PART_NAME"
for f in "$@"; do
  echo "== platform_check_image $f ($(wc -c < $f) bytes, md5 $(md5sum $f | cut -d' ' -f1))"
  platform_check_image "$f"
  echo "== rc=$?"
done
