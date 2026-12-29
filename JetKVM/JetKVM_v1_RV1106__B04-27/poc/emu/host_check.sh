#!/bin/sh
# Host-side check after `run_vm.py --mode flash` (B04-27): what did the vendor rk_ota write?
# usage: host_check.sh <_work dir>
set -u
W=$1
N=49713152   # size of system.img inside the package
echo "## host-side check after 'flash' run ($(date -Is))"
echo "--- stand-in partition system_b (labB) vs the tampered package member system.img"
if cmp -n $N "$W/slot_b.img" "$W/pocpkg/system.img"; then
    echo "cmp: IDENTICAL -> the first $N bytes of system_b are exactly the tampered system.img"
fi
echo "sha256(system_b[0:$N])        $(head -c $N "$W/slot_b.img" | sha256sum | cut -d' ' -f1)"
echo "sha256(tampered system.img)   $(sha256sum "$W/pocpkg/system.img" | cut -d' ' -f1)"
echo "sha256(vendor system.img)     $(sha256sum "$W/images/system.img" | cut -d' ' -f1)"
echo "--- stand-in partition system_a (labA), not selected by rk_ota"
echo "sha256(system_a[0:$N])        $(head -c $N "$W/slot_a.img" | sha256sum | cut -d' ' -f1)"
echo "--- inode injected by the PoC, inside the flashed partition"
debugfs -R "stat /etc/init.d/S19poc" "$W/slot_b.img" 2>/dev/null | sed -n '1p;6p'
echo "--- same path in the vendor image"
debugfs -R "stat /etc/init.d/S19poc" "$W/images/system.img" 2>&1 | tail -1
echo "--- A/B metadata in misc (offset 2048) after rk_ota --misc=update"
xxd -s 2048 -l 32 "$W/misc.img"
echo "--- package sha256"
sha256sum "$W/update_ota_poc.tar" "$W/pocpkg/uboot.img" "$W/pocpkg/boot.img" | sed "s#$W/##"
