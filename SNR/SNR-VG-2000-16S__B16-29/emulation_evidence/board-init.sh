#!/bin/sh
echo '=== synthetic board metadata (zero attached telephony ports) ==='
insmod /kmods/overlay.ko
mkdir -p /run/pr/lower /run/pr/upper /run/pr/work
mount -t proc proc /run/pr/lower
echo 0 > /run/pr/upper/resistance_flag
echo 0 > /run/pr/upper/port_num
echo 0 > /run/pr/upper/board_version
mount -t overlay overlay -o lowerdir=/run/pr/lower,upperdir=/run/pr/upper,workdir=/run/pr/work /proc
for i in /proc/resistance_flag /proc/port_num /proc/board_version; do echo "$i"; cat "$i"; done
ls -l /dev/spidev*
for dev in /dev/spidev*; do
    if test -c "$dev"; then ln -sf "$dev" /dev/spiS0; break; fi
done
ls -l /dev/spiS0
