#!/bin/sh
# Executed in the RAM-only Malta guest, before /init.
echo '[LAB] trial with board ID from supportlist line 1'
for n in 1 2; do
    mv "/dev/mtd$n" "/lab/orig-mtd$n"
    cp "/lab/env$n" "/dev/mtd$n"
done
echo '[LAB] testing firmware environment reader'
if ! /bin/fw_printenv magic_number | /bin/grep '^magic_number=0x60412020'; then
    echo '[LAB] regular file not supported. Restore nodes and provide board values via fw_printenv facade.'
    for n in 1 2; do
        rm -f "/dev/mtd$n"
        mv "/lab/orig-mtd$n" "/dev/mtd$n"
    done
    mkdir -p /lab/vendor
    mv /bin/fw_printenv /lab/vendor/fw_printenv
    for n in fw_printsys fw_setsys fw_setenv; do
        rm -f "/bin/$n"
        ln -s /lab/vendor/fw_printenv "/bin/$n"
    done
    cp /lab/board-read /bin/fw_printenv
    chmod 755 /bin/fw_printenv
fi
/bin/fw_printenv magic_number
