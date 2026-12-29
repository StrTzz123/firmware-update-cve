#!/bin/bash
# Run the vendor signature verifier (verifyImageFileSignature in ISS.exe) under qemu-arm inside a
# chroot jail whose /etc is the firmware's own /etc (B11-07).
#
# usage: run_verify.sh <unpacked_rootfs> <ISS_verify.bin> <work_dir> <name> <trust_anchor.crt> <image> <sig>
#   trust_anchor.crt : file that /etc/image.crt will point to (firmware's official.crt / developer.crt,
#                      or a test bundle); "image.crt" keeps the shipped symlink
#
# The image is copied into a tmpfs mounted inside the namespace: the vendor glibc-2.15 stat() fails with
# EOVERFLOW on this host filesystem (64-bit inode numbers), which is an artefact of the host, not of the
# firmware.  The signature file is only open()/read()ed, so it can stay on the normal filesystem.
set -u
ROOTFS=$1; HARNESS=$2; WORK=$3; NAME=$4; CRT=$5; IMG=$6; SIG=$7
HERE=$(cd "$(dirname "$0")" && pwd)
J="$WORK/jailv_$NAME"
rm -rf "${J:?}"; mkdir -p "$J/etc" "$J/dev" "$J/tmp" "$J/proc" "$J/data" "$J/usr/bin" "$J/var/run" "$J/var/log"
cp -a "$ROOTFS/lib" "$J/lib"
cp -a "$ROOTFS/usr/lib" "$J/usr/lib"
cp "$HARNESS" "$J/usr/bin/ISS.exe"; chmod 755 "$J/usr/bin/ISS.exe"
cp -a "$ROOTFS/etc/." "$J/etc/"                 # the firmware's real /etc
case "$CRT" in /*) ;; *) CRT="$PWD/$CRT" ;; esac
if [ "$CRT" != "image.crt" ]; then
    rm -f "${J:?}/etc/image.crt"; cp "$CRT" "$J/etc/trust_anchor.crt"
    ln -s /etc/trust_anchor.crt "$J/etc/image.crt"
fi
cp "$SIG" "$J/tmp/image.sign"
cp /usr/bin/qemu-arm "$J/tmp/qemu-arm"; chmod 755 "$J/tmp/qemu-arm"

echo "### scenario: $NAME"
echo "# /etc/image.crt -> $(readlink "$J/etc/image.crt")"
if [ "$(readlink "$J/etc/image.crt")" = "/etc/trust_anchor.crt" ]; then
    echo "# certificates in the trust anchor (PEM blocks: $(grep -c 'BEGIN CERTIFICATE' "$J/etc/trust_anchor.crt")):"
fi
echo "# image sha256: $(sha256sum < "$IMG" | cut -c1-64)  size $(stat -c %s "$IMG")"
echo "# signature sha256: $(sha256sum < "$SIG" | cut -c1-64)  size $(stat -c %s "$SIG")"
echo "# unshare -Urmn --fork --kill-child python3 chroot_exec.py <jail> --bind /dev/null:/dev/null --tmpfs /data --copy <image>:/data/image --"
echo "#   /tmp/qemu-arm -L / /usr/bin/ISS.exe /etc/image.crt /data/image /tmp/image.sign"
timeout -k 5 150 unshare -Urmn --fork --kill-child /usr/bin/python3 "$HERE/chroot_exec.py" "$J" \
    --bind /dev/null:/dev/null --tmpfs /data --copy "$IMG:/data/image" -- \
    /tmp/qemu-arm -L / /usr/bin/ISS.exe /etc/image.crt /data/image /tmp/image.sign </dev/null
echo "# qemu-arm exit code: $?"
