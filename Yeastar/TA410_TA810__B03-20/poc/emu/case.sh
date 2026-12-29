#!/bin/sh
# B03-20 PoC, Level 2: runs inside the jail under the vendor busybox sh (ARM, qemu-arm).
# $1 = image name (official | poc | poc_wrongpw | poc_stalemd5).
PATH=/sbin:/usr/sbin:/bin:/usr/bin; export PATH
export LD_PRELOAD=/emu/i2cshim.so   # lab stand-in for the I2C eeprom (i2cshim.c); guest processes only
img="$1"
echo "# guest identity: $(id)"
echo "# running firmware: /home/osver=$(cat /home/osver)"
echo "# staged update image: /persistent/imageupdate/uImage  $(ls -l /persistent/imageupdate/uImage | awk '{print $3}') bytes"
echo
echo "# 1. what the device-side unzip (vendor /bin/ysunzip) does with the image and the hard-coded password"
echo "\$ ysunzip -P qazxcvvfrewsd321 -t /persistent/imageupdate/uImage"
ysunzip -P qazxcvvfrewsd321 -t /persistent/imageupdate/uImage 2>&1
echo "# ysunzip exit code: $?"
echo
echo "# 2. device-side entry point (etc/init.d/persistent_mount.sh:26) - vendor binary, unmodified"
echo "\$ /bin/firmware_detect /persistent/imageupdate/uImage"
/bin/firmware_detect /persistent/imageupdate/uImage
echo "# firmware_detect exit code: $?"
echo
echo "# files that reached the updater stage (/ramdisk1/firmware):"
ls -l /ramdisk1/firmware 2>&1 | awk '{print "   " $3, $NF}'
echo "# ---- /tmp/update.log (stdout/stderr of the vendor ysunzip and tar) ----"
cat /tmp/update.log 2>&1
echo "# ---- /persistent/syslogs/firmware_update.log ----"
cat /persistent/syslogs/firmware_update.log 2>&1
mkdir -p /emu/out/$img && /bin/cp /ramdisk1/firmware/firmware.ext2 /emu/out/$img/ 2>/dev/null
exit 0
