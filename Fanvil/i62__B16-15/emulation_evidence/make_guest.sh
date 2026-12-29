#!/usr/bin/env bash
set -euo pipefail
cd "$BASE"
R="$BASE/_work/root"
if [[ ! -e "$R" ]]; then
  cp -a _work/fs2296860 "$R"
  cp -a _work/fs9976860/. "$R/customer/"
  cp -a _work/fs17423388/. "$R/config/"
  mkdir "$R/lab"
  cp "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko "$R/lab/"
fi
install -m 0755 out/guest-init.sh "$R/init"
cp -a _work/fs9976860/demo.sh "$R/customer/demo.sh"
rm -f "$R/lab/ifname"
if [[ ${1:-normal} = nic ]]; then
  CGO_ENABLED=0 GOARCH=arm GOARM=7 GOOS=linux GOENV=off GOPATH="$BASE/_work/gopath" GOPROXY=off go build -p 2 -trimpath -o "$R/lab/ifname" out/ifname.go
  sed -i 's@^ifconfig eth0 192.*@mount -t sysfs sysfs /sys\n/lab/ifname\numount /sys\nifconfig br0 192.168.1.179 netmask 255.255.255.0 up@' "$R/init"
  sed -i 's|^[[:space:]]*\./I10V \&.*$|	( ./I10V; echo "LAB I10V exit=$?" ) \&|' "$R/customer/demo.sh"
  { diff -u out/guest-init.sh "$R/init" || test $? = 1
    diff -u _work/fs9976860/demo.sh "$R/customer/demo.sh" || test $? = 1
  } >out/nic.diff
elif [[ ${1:-normal} = post ]]; then
  # Simulate a front-panel key event in the initramfs copy only.
  sed -i 's/retValue=`getFirstEvent`/retValue="lab@108"/' "$R/customer/demo.sh"
  diff -u _work/fs9976860/demo.sh "$R/customer/demo.sh" >out/post.diff || test $? = 1
fi
(cd "$R" && find . -print0 | LC_ALL=C sort -z | cpio --null --quiet -o -H newc --owner=0:0 | gzip -1 >"$BASE/_work/guest.cpio.gz")
