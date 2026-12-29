#!/bin/sh
# Runs inside the QEMU guest (mipsel, D-Link DIR-878 rootfs).
# 1) try to start a syslog collector (the vendor d_log() lines also go to /dev/console)
syslogd -n -O /tmp/syslog.log -s 256 -b 0 > /tmp/syslogd.err 2>&1 &
SP=$!
sleep 2
# 2) images handed to the vendor's d_firmware_check() (libglobal.so) via the harness
printf "/ro_verifier/official.bin\n/ro_verifier/tampered.bin\n/ro_verifier/forged.bin\n/ro_verifier/forged_rootfs.bin\n/ro_verifier/arbitrary.bin\n" > /tmp/fwcheck_files
LD_PRELOAD=/ro_verifier/fwcheck_shim.so /usr/bin/dmsc > /tmp/fwcheck.out 2>&1
echo "harness exit code: $?" >> /tmp/fwcheck.out
sleep 1
kill $SP 2>/dev/null
# 3) prove which bytes were checked inside the guest
echo "--- md5sum of the images checked in the guest ---" >> /tmp/fwcheck.out
md5sum /ro_verifier/official.bin /ro_verifier/tampered.bin /ro_verifier/forged.bin /ro_verifier/forged_rootfs.bin /ro_verifier/arbitrary.bin >> /tmp/fwcheck.out 2>&1
