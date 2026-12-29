#!/bin/bash
# B03-20 PoC, Level 2, step 2b: runs as PID 1 of the private namespaces.  Invoked by jail_run.sh:
#   jail_inner.sh <jail root> <image>      (uid 0 mapped to the invoking user)
set -u
R="$1"; img="$2"
mkdir -p "$R/proc" "$R/dev" "$R/tmp" "$R/persistent" "$R/var/log" "$R/var/tmp"
mount --rbind /proc "$R/proc"
mount --rbind /dev "$R/dev"
mount -t tmpfs tmpfs "$R/dev/shm"      # /ramdisk1 -> /dev/shm, private to this namespace
mount -t tmpfs tmpfs "$R/tmp"
mount -t tmpfs tmpfs "$R/persistent"   # the yaffs2 persistent partition, empty (idle device)
mkdir -p "$R/persistent/syslogs" "$R/persistent/imageupdate"
rm -f "$R/ramdisk1"             # firmware_detect recreates it (ln -sf /dev/shm /ramdisk1)
/bin/cp -f "$R/emu/images/$img.bin" "$R/persistent/imageupdate/uImage"   # what WebCGI / wget / tftp stored
exec chroot "$R" /bin/sh "${B03_CASE:-/emu/case.sh}" "$img"
