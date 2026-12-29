#!/bin/sh
# B09-02 Level 2 check: the vendor busybox tar on the forged incremental package - the two commands that
# /etc/firm.sh and /bin/server run on an accepted package.  Runs inside the jail built by l2_jail_build.sh
# (vendor userland under qemu-arm, uid 0 in a user namespace); put the output of poc/forge_incremental.py (inc.pkg) in poc/emu/l2_files/ first.
#   usage: bash poc/emu/l2_jail_run.sh <work_dir> poc/emu/l2_tar_check.sh tartest2     -> <work_dir>/l2/out/tartest2.txt
PATH=/sbin:/usr/sbin:/bin:/usr/bin; export PATH
mkdir -p /tmp/ramdisk1; cp "/emu/$1/inc.pkg" /tmp/ramdisk1/image.binary1
echo "# package: $(stat -c %s /tmp/ramdisk1/image.binary1) bytes, last 16 bytes: [$(tail -c 16 /tmp/ramdisk1/image.binary1)]"
echo "\$ tar -jtf /tmp/ramdisk1/image.binary1 | grep -w install.xml      (firm.sh)"
tar -jtf /tmp/ramdisk1/image.binary1 | grep -w install.xml; echo "exit code: $?"
echo "\$ tar -jxvf /tmp/ramdisk1/image.binary1 -C /tmp/                  (/bin/server, vaddr 0x2b7230)"
tar -jxvf /tmp/ramdisk1/image.binary1 -C /tmp/; echo "exit code: $?"
ls -la /tmp/install.xml /tmp/wti_lab_marker.sh 2>&1
echo "=== B09-02 L2 TAR CHECK DONE ==="
