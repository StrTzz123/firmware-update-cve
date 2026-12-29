#!/bin/bash
# B11-01 (Ruijie RG-EG2100-P, RGOS 11.9(4)B12P3) -- Level-2 emulation of the device-side
# package reader with qemu-user.
#
#   run_emulation.sh <rootfs_dir> <packages_dir> <work_dir>
#
# <rootfs_dir>    extraction of rootfs.ext3 from the vendor package (read-only)
# <packages_dir>  holds official.bin, poc_lazy.bin, poc_restamped.bin
# <work_dir>       scratch (must be empty; results are written to <work_dir>/out)
#
# The vendor rootfs is bind-mounted as / inside a bubblewrap jail and the firmware's
# own binaries (/usr/bin/rpm2cpio, /usr/bin/rpm -> librpm.so.2.0.0) are executed there
# with the static x86-64 qemu-mipsel.  Nothing from the host userland is visible.
set -u
RF=$1; PKG=$2; WD=$3
QEMU=/usr/bin/qemu-mipsel
mkdir -p "$WD/out"; for p in official poc_lazy poc_restamped; do mkdir -p "$WD/x_$p"; done
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH     # host cpio only consumes the vendor rpm2cpio byte stream
JAIL() {   # JAIL <cwd> -- <guest command...>
        local cwd=$1; shift; [ "${1:-}" = "--" ] && shift
        bwrap --unshare-user --unshare-pid --unshare-net --uid 0 --gid 0 --die-with-parent --new-session \
                --ro-bind "$RF" / --dev /dev --ro-bind /proc /proc --tmpfs /tmp \
                --ro-bind /usr/bin/qemu-mipsel /tmp/qemu-mipsel --ro-bind "$PKG" /tmp/pkg \
                --chdir "$cwd" -- "$@"
}
for p in official poc_lazy poc_restamped; do
  echo "################ [$p] vendor /usr/bin/rpm2cpio (librpm.so.2.0.0 from the firmware, qemu-mipsel user mode)"
  JAIL /tmp -- /tmp/qemu-mipsel -cpu 74Kf /usr/bin/rpm2cpio /tmp/pkg/$p.bin > "$WD/out/$p.cpio" 2> "$WD/out/$p.rpm2cpio.err"
  echo "exit=$? bytes=$(stat -c %s "$WD/out/$p.cpio") md5=$(md5sum < "$WD/out/$p.cpio" | cut -d' ' -f1)"
  sed 's/^/    stderr: /' "$WD/out/$p.rpm2cpio.err"
  ( cd "$WD/x_$p" && cpio -idv --quiet '*u-boot-nbr900e-emmc.bin' < "$WD/out/$p.cpio" 2>/dev/null )
  echo "    bootloader member extracted from the vendor byte stream:"
  echo "      size=$(stat -c %s "$WD/x_$p/u-boot-nbr900e-emmc.bin" 2>/dev/null) sha256=$(sha256sum < "$WD/x_$p/u-boot-nbr900e-emmc.bin" 2>/dev/null | cut -c1-64)"
  echo "      bytes at 0x800: $(dd if="$WD/x_$p/u-boot-nbr900e-emmc.bin" bs=1 skip=2048 count=70 2>/dev/null | tr -d '\000')"
  echo "---- [$p] vendor /usr/bin/rpm -K -v (rpmCheckSig; does not run under qemu-user, kept as a negative control)"
  JAIL /tmp -- /tmp/qemu-mipsel -cpu 74Kf /usr/bin/rpm -K -v /tmp/pkg/$p.bin 2>&1 | sed 's/^/    /'
  echo "    exit=${PIPESTATUS[0]}"
done
echo "################ control: 4 bytes flipped inside the gzip payload of poc_restamped.bin, digests NOT re-stamped"
cp "$PKG/poc_restamped.bin" "$WD/out/poc_corrupt.bin"
printf '\x00\x01\x02\x03' | dd of="$WD/out/poc_corrupt.bin" bs=1 seek=2000000 conv=notrunc status=none
mkdir -p "$WD/pkgs2"; cp "$WD/out/poc_corrupt.bin" "$WD/pkgs2/poc_corrupt.bin"
PKG="$WD/pkgs2" JAIL /tmp -- /tmp/qemu-mipsel -cpu 74Kf /usr/bin/rpm -K -v /tmp/pkg/poc_corrupt.bin 2>&1 | sed 's/^/    /'
echo "    exit=${PIPESTATUS[0]}"
PKG="$WD/pkgs2" JAIL /tmp -- /tmp/qemu-mipsel -cpu 74Kf /usr/bin/rpm2cpio /tmp/pkg/poc_corrupt.bin > "$WD/out/poc_corrupt.cpio" 2> "$WD/out/poc_corrupt.err"
echo "    rpm2cpio exit=$? bytes=$(stat -c %s "$WD/out/poc_corrupt.cpio")"; sed 's/^/    stderr: /' "$WD/out/poc_corrupt.err"
echo "################ done"
