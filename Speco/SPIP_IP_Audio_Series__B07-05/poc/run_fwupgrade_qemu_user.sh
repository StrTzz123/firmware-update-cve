#!/usr/bin/env bash
# Run the UNMODIFIED vendor flasher bin/fwupgrade (ARM EABI5 soft-float, uClibc binary)
# under qemu-arm, sandboxed with bwrap so that nothing it does can reach the host:
#   * /sbin and /fwup are empty tmpfs  -> its reboot helpers do not exist
#   * LD_PRELOAD lab shim only logs system()/popen() command strings instead of forking a shell
#   * /dev/mtdblock7 (the "app" partition it flashes) is an 8 MiB scratch FILE
# usage: run_fwupgrade_qemu_user.sh <lab_dir> <image.bin> [tag]
#   lab_dir must contain: sysroot/lib/ (Debian armel glibc + compat libc.so.0; ld-uClibc.so.0 -> ld-linux.so.3),
#                         labshim.so, rootfs/bin/fwupgrade (from the firmware's JFFS2 payload)
set -u
LAB=$(readlink -f "$1"); IMG=$(readlink -f "$2"); TAG=${3:-run}
export PATH=/usr/bin:/bin
mkdir -p "$LAB/out"
# fwupgrade copies argv[1] with strncpy(buf, argv[1], 0x40): the image path must be < 64 chars
# (on the device it is /var/TMPFW.bin), hence the short bind name /fw.bin.
SIZE=$(stat -c %s "$IMG")
bwrap --unshare-all --die-with-parent \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --tmpfs /sbin --tmpfs /tmp --dev /dev --tmpfs /data --tmpfs /fwup --dir /var \
  --ro-bind "$LAB/sysroot" "$LAB/sysroot" --ro-bind "$LAB/rootfs" "$LAB/rootfs" \
  --ro-bind "$LAB/labshim.so" "$LAB/labshim.so" --ro-bind "$IMG" /fw.bin --bind "$LAB/out" "$LAB/out" \
  --chdir /tmp \
  /bin/sh -c '
    dd if=/dev/zero of=/dev/mtdblock7 bs=65536 count=128 2>/dev/null
    echo "== qemu-arm: vendor bin/fwupgrade /fw.bin /dev/mtdblock7 1  (/dev/mtdblock7 = 8 MiB zero scratch file) =="
    sha256sum /fw.bin
    qemu-arm -L "'"$LAB"'/sysroot" -E LD_PRELOAD="'"$LAB"'/labshim.so" "'"$LAB"'/rootfs/bin/fwupgrade" /fw.bin /dev/mtdblock7 1
    echo "[fwupgrade exit status: $?]"
    echo "== /tmp/fwupgrade.log (written by the vendor flasher) =="
    cat /tmp/fwupgrade.log
    echo "== /dev/mtdblock7 after run =="
    ls -l /dev/mtdblock7
    echo "md5(payload of /fw.bin [0x3C:])     = $(dd if=/fw.bin bs=1 skip=60 2>/dev/null | md5sum | cut -d" " -f1)"
    echo "md5(/dev/mtdblock7 [0x3C:0x3C+len]) = $(dd if=/dev/mtdblock7 bs=1 skip=60 count='"$((SIZE-60))"' 2>/dev/null | md5sum | cut -d" " -f1)"
    cp /dev/mtdblock7 "'"$LAB"'/out/'"$TAG"'.mtd7" ' 2>&1
