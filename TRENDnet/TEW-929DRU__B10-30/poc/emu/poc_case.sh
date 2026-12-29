#!/bin/sh
# poc_case.sh <label> <image under /images>   -- runs INSIDE the jail (vendor binaries under qemu-aarch64)
label=$1; img=$2
# device facts the jail has to provide: /tmp/sysinfo/board_name is filled at boot by the board detection; it must be
# AP-MP03.5-C1_256M16_DDR3 because platform.sh:468-474 requires a FIT node "ddr-${board}" (see the FIT listing).
mkdir -p /tmp/sysinfo; echo "AP-MP03.5-C1_256M16_DDR3" > /tmp/sysinfo/board_name
rm -f /tmp/image_result
cp "$img" /tmp/firmware.img
echo "### case: $label   (image: $img)"
echo '$ ls -l /tmp/firmware.img; head -c 18 /tmp/firmware.img; echo; md5sum /tmp/firmware.img'
ls -l /tmp/firmware.img; head -c 18 /tmp/firmware.img; echo; md5sum /tmp/firmware.img
echo '$ um_handle_header remove image /tmp/firmware.img'
um_handle_header remove image /tmp/firmware.img; echo "rc=$?"
echo '$ cat /tmp/image_result 2>&1'
cat /tmp/image_result 2>&1
echo '$ head -c 4 /tmp/firmware.img | hexdump -C | head -1; ls -l /tmp/firmware.img'
head -c 4 /tmp/firmware.img | hexdump -C | head -1; ls -l /tmp/firmware.img
echo '$ sysupgrade -T /tmp/firmware.img'
sysupgrade -T /tmp/firmware.img; echo "rc=$?"
echo '$ dumpimage -c /tmp/firmware.img'
dumpimage -c /tmp/firmware.img; echo "rc=$?"
