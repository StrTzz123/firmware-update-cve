#!/bin/sh
# mkdevice.sh <rootfs> <secure-keys 0|1>
#
# Creates the synthetic device state inside an unpacked BrightSign rootfs so that the
# vendor updater can be run under qemu-user:
#   /proc/boardid   - text file with the format printed by the kernel's boardid driver
#                     ("Family: %s\n%s-version: %s\nID: %lu\nSecure-keys: %lu\n
#                      Secure-boot: %lu\nSecure-ID: %s\n", p_ma_kernel @ 0xacccd2)
#   /proc/mtd       - partition table (names taken from BOLT / writefw_ma.sh; sizes are
#                     synthetic and chosen to be self-consistent, NOT a dump of a device)
#   /dev/mtdN       - stand-ins for the NAND partitions: never-written sparse
#                     files, except the small nvram/devid/macadr partitions which
#                     are materialised as erased (0xFF) flash
#                     (on a filesystem without sparse files, e.g. CephFS, truncate
#                     allocates ~1 GiB -- delete the scratch rootfs after the run)
set -eu
ROOT=$1
SK=$2
FAMILY=malibu
ID=6                                 # checks_ma.sh accepts board IDs 6|7|8|x
BOLT=7.1.42                          # version writefw_ma.sh upgrades the bootloader from
VER=8.2.82

mkdir -p $ROOT/proc $ROOT/dev $ROOT/storage/usb $ROOT/storage/flash $ROOT/run $ROOT/var/run $ROOT/tmp
rm -f $ROOT/dev/mtd* $ROOT/run/* $ROOT/var/run/*

printf 'Family: %s\nBOLT-version: %s\nID: %s\nSecure-keys: %s\nSecure-boot: 0\nSecure-ID: 0\n' \
       "$FAMILY" "$BOLT" "$ID" "$SK" > $ROOT/proc/boardid

cat > $ROOT/proc/mtd <<MTD
dev:    size   erasesize  name
mtd0: 20000000 00020000 "flash0"
mtd1: 00100000 00020000 "flash0.nvram"
mtd2: 00040000 00020000 "flash0.devid"
mtd3: 00040000 00020000 "flash0.macadr"
mtd4: 00c00000 00020000 "flash0.rescue"
mtd5: 00400000 00020000 "flash0.bolt"
mtd6: 00800000 00020000 "flash0.kernel"
mtd7: 1e660000 00020000 "flash0.ubi"
MTD

# sparse files: only mtd1 (nvram), mtd2 (devid) and mtd3 (macadr) are materialised (small);
# the big partitions are never read by check-for-update, only their size is reported.
for i in 0 4 5 6 7; do
    sz=$(awk -v n="mtd$i:" '$1==n{print $2}' $ROOT/proc/mtd)
    truncate -s $((0x$sz)) $ROOT/dev/mtd$i
done
for i in 1 2 3; do
    sz=$(awk -v n="mtd$i:" '$1==n{print $2}' $ROOT/proc/mtd)
    tr '\000' '\377' < /dev/zero | head -c $((0x$sz)) > $ROOT/dev/mtd$i
done
echo "device state written: Secure-keys=$SK into $ROOT/proc/boardid"
