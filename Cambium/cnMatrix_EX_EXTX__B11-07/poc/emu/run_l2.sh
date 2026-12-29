#!/bin/bash
# Level-2 (qemu-user) PoC for B11-07: run the vendor CLI handler `cli_cust_boot_allow_dev_key`
# from ISS.exe under qemu-arm inside a chroot jail whose /etc is the firmware's own /etc.
#
# usage: run_l2.sh <unpacked_rootfs> <ISS_harness.bin> <work_dir> <case>
#   case: wrong   -> "boot allow_dev_key" with a wrong password
#         enable  -> "boot allow_dev_key" with the hardcoded password
#         disable -> "no boot allow_dev_key" with the hardcoded password (restores official.crt)
#
# Every case starts from a fresh copy of the firmware's /etc (image.crt -> official.crt).
set -u
ROOTFS=$1; HARNESS=$2; WORK=$3; CASE=$4
HERE=$(cd "$(dirname "$0")" && pwd)
J="$WORK/jail_$CASE"
rm -rf "${J:?}"; mkdir -p "$J/etc" "$J/dev" "$J/tmp" "$J/proc" "$J/usr/bin" "$J/var/run" "$J/var/log"
cp -a "$ROOTFS/lib" "$J/lib"
cp -a "$ROOTFS/usr/lib" "$J/usr/lib"
cp "$HARNESS" "$J/usr/bin/ISS.exe"; chmod 755 "$J/usr/bin/ISS.exe"
cp -a "$ROOTFS/etc/." "$J/etc/"            # the firmware's real /etc (image.crt -> official.crt, developer.crt)
cp /usr/bin/qemu-arm "$J/tmp/qemu-arm"; chmod 755 "$J/tmp/qemu-arm"

state() { (cd "$J" && ls -l etc/image.crt etc/official.crt etc/developer.crt | sed 's/^tangzhizhuo [0-9]* [0-9]* //'); }
echo "### case: $CASE"
echo "# trust anchor before:"; state
case "$CASE" in
  wrong)   PW="wrong-password"; FLAG=1 ;;
  enable)  PW="go-cnMatrix";    FLAG=1 ;;
  disable) PW="go-cnMatrix";    FLAG=0 ;;
  *) echo "unknown case"; exit 2 ;;
esac
echo "# unshare -Urmn --fork --kill-child python3 chroot_exec.py <jail> -- /tmp/qemu-arm -L / /usr/bin/ISS.exe $FLAG"
echo "# stdin: $PW"
printf '%s\n' "$PW" | unshare -Urmn --fork --kill-child /usr/bin/python3 "$HERE/chroot_exec.py" "$J" \
    --bind /dev/null:/dev/null -- /tmp/qemu-arm -L / /usr/bin/ISS.exe "$FLAG"
echo "# qemu-arm exit code: $?"
echo "# trust anchor after:"; state
