#!/bin/sh
# Lab NAND for the emulated board (run once after the vendor boot finished): the three mtd-utils
# tools used by upload_firmware are shadowed by stand-ins in /sbin (first entry of PATH).
# They log every call to /lab/nand/flash.log and keep partition contents in /lab/nand/mtdN.
mkdir -p /lab/nand
cp /lab/shims/flash_eraseall /lab/shims/nandwrite /lab/shims/nanddump /sbin/
chmod 755 /sbin/flash_eraseall /sbin/nandwrite /sbin/nanddump
echo "installed lab stand-ins:"; ls -l /sbin/flash_eraseall /sbin/nandwrite /sbin/nanddump
echo "vendor tools left untouched:"; ls -l /usr/bin/flash_eraseall /usr/bin/nandwrite /usr/bin/nanddump
echo "MTD devices on this board: $(ls /dev/mtd* 2>&1 | head -1)"
