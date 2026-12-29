#!/usr/bin/env bash
# prep_lab.sh <lab_dir> <tools_dir>   — finish the lab tree after build_lab.sh:
#  * put the vendor rc.start at its installed path /flash/etc/rc.start (upgrade.sh line 143)
#  * install the stand-ins for the two baseline ldf utilities (/flash/apps/unzipapp, checkldf)
#  * add ext4 kernel modules for the persistent data disk, create the empty ext4 image
set -euo pipefail
LAB="$1"; T="$2"
W="$LAB/_work"
R="$W/rootfs"
test -d "$R/flash/apps/package"
# rc.start lives in /flash/etc on the device (upgrade.sh: mv ... /flash/etc/rc.start)
mkdir -p "$R/flash/etc"
if [ -f "$R/flash/rc.start" ]; then mv "$R/flash/rc.start" "$R/flash/etc/rc.start"; fi
chmod 755 "$R/flash/etc/rc.start"
# stand-ins for baseline utilities that are NOT part of the package
install -m 755 "$T/obj/unzipapp" "$R/flash/apps/unzipapp"
install -m 755 "$T/obj/unzipapp" "$R/flash/apps/checkldf"
# ext4 (module in the armmp kernel) + deps
dpkg-deb --fsys-tarfile "$W/debs/linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb" | tar -x -C "$W/debroot" -f - \
    ./lib/modules/6.1.0-50-armmp/kernel/fs/ext4/ext4.ko \
    ./lib/modules/6.1.0-50-armmp/kernel/fs/jbd2/jbd2.ko \
    ./lib/modules/6.1.0-50-armmp/kernel/fs/mbcache.ko
dpkg-deb --fsys-tarfile "$W/debs/linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb" | tar -x -C "$W/debroot" -f - \
    ./lib/modules/6.1.0-50-armmp/kernel/lib/crc16.ko ./lib/modules/6.1.0-50-armmp/kernel/crypto/crc32c_generic.ko
for m in ext4 jbd2 mbcache crc16 crc32c_generic; do
    cp "$(find "$W/debroot/lib/modules" -name "$m.ko")" "$R/lab/$m.ko"
done
# (the three persistent disk images are created by vm.py start)
sha256sum "$R/flash/apps/unzipapp" "$R/flash/apps/checkldf" "$R/flash/etc/rc.start"
echo PREP_DONE
