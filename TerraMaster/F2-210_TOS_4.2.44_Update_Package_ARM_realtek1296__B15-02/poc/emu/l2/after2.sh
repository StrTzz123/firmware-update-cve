#!/bin/dashlog
# Post-install state of the emulated TOS rootfs, after the unmodified vendor `install` ran on the tampered package.
echo "=== post-install state inside the emulated TOS 4.2.44 rootfs (uid $(id -u)) ==="
echo "--- /etc/init.d/S99b1502poc  (planted by the 'attacker'; did not exist before the update)"
cat /etc/init.d/S99b1502poc
echo "--- boot enable link installed by the package (same form as /etc/init.d/<name> enable creates)"
ls -la /etc/rc.d/S99b1502poc /etc/rc.d/S50telnet 2>/dev/null
echo "--- sha256"
sha256sum /etc/init.d/S99b1502poc /tmp/firmware_1g.img
cat /lab/img/sha.txt
echo "--- what rc.common/procd does with an enabled init script at boot: call its start() (vendor busybox sh)"
/usr/bin/qemu-aarch64 /bin/busybox sh -c '. /etc/init.d/S99b1502poc; start; echo "start() rc=$?"; cat /tmp/b1502_pwned.txt'
echo "--- update.restart flag"
ls -la /tmp/update.restart
