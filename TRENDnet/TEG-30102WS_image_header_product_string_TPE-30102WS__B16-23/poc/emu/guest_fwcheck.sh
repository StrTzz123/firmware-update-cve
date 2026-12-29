#!/bin/sh
# B16-23 PoC, runs inside the emulated device as a sysinit hook right after the
# firmware's own /etc/init.d/rcS.  Each LD_PRELOADed harness loads one image and
# calls the unmodified vendor verifier in /usr/bin/switch_app (see
# poc/fwcheck_preload.c).  Exit status 42 = accepted by the vendor check, 43 = rejected.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
ulimit -c 0
echo '=== B16-23 PoC: start ==='
echo "guest: $(uname -m) $(uname -r), rootfs: $(. /etc/os-release; echo $PRETTY_NAME), switch_app: $(sha256sum /usr/bin/switch_app | cut -c1-16)"
for t in orig forged forged_nostamp; do
    echo "--- image $t.mfi: sha256=$(sha256sum /b16/$t.mfi | cut -c1-64) size=$(wc -c < /b16/$t.mfi)"
    LD_PRELOAD=/b16/fwcheck_$t.so /usr/bin/switch_app 2>&1
    echo "--- switch_app exit status: $?  (42 = vendor check ACCEPTED, 43 = REJECTED)"
done
echo '=== B16-23 PoC: done ==='
