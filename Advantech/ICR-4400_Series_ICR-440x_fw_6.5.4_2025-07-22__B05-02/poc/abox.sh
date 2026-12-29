#!/bin/sh
# Runs INSIDE the sandbox (host dash): see emulate_fwupdate.sh. $PATH makes abox's shell commands resolve
# to the /wrappers shims, which hand the *vendor* binaries to qemu-aarch64 (see xl.c).
PATH=/wrappers:/bin:/usr/bin:/sbin:/usr/sbin; export PATH
mkdir -p /var/run            # created by rc.sysinit at boot on the device (the image ships /var empty)
cp /host/pubkey.vendor.pem /etc/ssl/pubkey.pem
echo "## [0] /etc/ssl/pubkey.pem (trust anchor) initialised with the SHIPPED vendor key"
openssl dgst -sha256 /etc/ssl/pubkey.pem /host/attacker_pub.pem
n=1
while [ -e /tmp/pkg$n.bin ]; do
  echo; echo "## [$n] # /usr/sbin/fwupdate -i /tmp/pkg$n.bin"
  /host/qemu ${QEMUOPT:-} -L / /usr/sbin/fwupdate -i /tmp/pkg$n.bin 2>&1; echo "   (exit code $?)"
  echo "   commands abox executed:"; grep '' /tmp/xl.log | grep -v -e '/host/' -e '-p /var/run' -e 'xl.log' | grep ' -c '
  echo "   /tmp after the run:"; ls -la /tmp | grep -e ' x ' -e rootfs
  echo "   trust anchor now:"; openssl dgst -sha256 /etc/ssl/pubkey.pem
  n=$((n+1))
done
