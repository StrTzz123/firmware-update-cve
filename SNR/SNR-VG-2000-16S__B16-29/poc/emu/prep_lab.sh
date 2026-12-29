#!/usr/bin/env bash
# prep_lab.sh <lab_dir> <poc_dir>
# Finish the guest tree after the Codex build procedure (emulation_evidence/commands.sh, run up to
# configure.sh with LAB=<lab_dir>):
#  * stand-ins for the two baseline ldf utilities (/flash/apps/unzipapp, checkldf), built from
#    poc/unzipapp.c — the real ones are in the device base system, not in the update package;
#  * ext4 + virtio-blk kernel modules for the three persistent data disks;
#  * the lab init (poc/emu/guest-init.sh).
set -euo pipefail
LAB="$1"; POC="$2"
W="$LAB/_work"
G="$W/guest"
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
test -d "$G/flash/apps/package" && test -f "$W/deb/kernel.deb" && test -f "$W/spi.dtb"
mkdir -p "$W/obj"
clang --target=arm-linux-gnueabihf -march=armv7ve -mfloat-abi=soft -nostdlib -static -fuse-ld=lld \
    -o "$W/obj/unzipapp" "$POC/unzipapp.c"
file "$W/obj/unzipapp" | cut -c1-160
install -m 755 "$W/obj/unzipapp" "$G/flash/apps/unzipapp"
install -m 755 "$W/obj/unzipapp" "$G/flash/apps/checkldf"
k=6.1.0-50-armmp
mkdir -p "$W/kernel"
dpkg-deb --fsys-tarfile "$W/deb/kernel.deb" | tar -x -C "$W/kernel" -f - \
    "./lib/modules/$k/kernel/fs/ext4/ext4.ko" "./lib/modules/$k/kernel/fs/jbd2/jbd2.ko" \
    "./lib/modules/$k/kernel/fs/mbcache.ko" "./lib/modules/$k/kernel/lib/crc16.ko" \
    "./lib/modules/$k/kernel/crypto/crc32c_generic.ko"
for m in ext4 jbd2 mbcache crc16 crc32c_generic; do
    cp "$(find "$W/kernel/lib/modules" -name "$m.ko")" "$G/kmods/$m.ko"
done
cp "$HOME/datasets/kernels/arm_virt/modules/virtio_blk.ko" "$G/kmods/virtio_blk.ko"
install -m 755 "$POC/emu/guest-init.sh" "$G/init"
ls -l "$G/kmods" "$G/flash/apps/unzipapp" "$G/flash/apps/checkldf" "$G/flash/etc/rc.start" "$G/init"
sha256sum "$G/flash/etc/rc.start" "$G/flash/apps/startapp.sh" "$G/opt/app.reference"
echo PREP_DONE
