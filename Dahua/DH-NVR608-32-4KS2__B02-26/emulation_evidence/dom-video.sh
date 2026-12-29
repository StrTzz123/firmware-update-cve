#!/bin/bash
set -eu
cd _work
cp dom_bin.fs dom_video.fs
cat >grub.conf <<'EOF'
default=0
timeout=0
title NVR QEMU video settings
root (hd0,0)
kernel			/bzImage root=/dev/ram0 rw init=/sbin/init ramdisk_size=327680 video=VGA-1:1280x1024-16@60 VGA-1=enable video=HDMI-A-1:1920x1080-16@60 HDMI-A-1=enable video=HDMI-A-2:1920x1080-16@60 HDMI-A-2=disable console=ttyS0,115200
initrd			/svr_image.gz
EOF
printf '%s\n' 'mkdir /grub' 'write grub.conf /grub/grub.conf' 'cat /grub/grub.conf' | debugfs -w -f - dom_video.fs
cp dom.raw dom_video.raw
dd if=dom_video.fs of=dom_video.raw bs=1M seek=1 conv=notrunc status=none

