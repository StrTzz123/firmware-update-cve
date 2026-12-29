#!/bin/bash
# B10-08 PoC stage: build the guest initramfs (firmware userspace + lab shims). Writes only inside the lab scratch tree.
set -euo pipefail
source "$(dirname "$(readlink -f "$0")")/env.sh"
g="$W/guest-poc"
if [ -e "$g" ]; then rm -rf -- "${g:?}"; fi
mkdir "$g"
cp -a "$W/rootfs/." "$g/"
mkdir "$g/lab"
mv "$g/usr" "$g/lab/payload"
cp -a "$W/boot-usr" "$g/usr"
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko "$g/lab/"
# 1) storage adaptation, identical to the Codex "adapted" stage (no MTD partitions in the VM)
s=etc/sysconfig/libexec/modules/service/service_mount_system
sed -i 's|^/bin/dd if=/dev/mtdblock3 .*|echo "[lab] using extracted SquashFS and volatile config"|;s|^/bin/mount -t squashfs /dev/ram1 /usr$|/lab/early bind /lab/payload /usr|;s|^/bin/mount -t jffs2 /dev/mtdblock4 |/lab/early bind /lab/cfg |' "$g/$s"
diff -u "$W/rootfs/$s" "$g/$s" >"$O/poc-storage.diff" || test "$?" = 1
# 2) lab shims (documented in the report): flash writer stand-in, loop-mount shim, ext2 helper
mv "$g/lab/payload/bin/flashcp" "$g/lab/payload/bin/flashcp.real"
cp "$S/lab_flashcp.sh" "$g/lab/payload/bin/flashcp"
rm "$g/lab/payload/bin/mount"
cp "$S/lab_mount.sh" "$g/lab/payload/bin/mount"
chmod 755 "$g/lab/payload/bin/flashcp" "$g/lab/payload/bin/mount"
{
echo "# lab modifications of the guest tree (B10-08 PoC stage)"
diff -u "$W/rootfs/$s" "$g/$s" || true
diff -u <(ls -l "$W/rootfs/bin/flashcp" "$W/rootfs/bin/mount") <(ls -l "$g/lab/payload/bin/flashcp" "$g/lab/payload/bin/flashcp.real" "$g/lab/payload/bin/mount") || true
cat "$S/lab_flashcp.sh" "$S/lab_mount.sh"
} >"$O/poc-lab-modifications.txt"
export CGO_ENABLED=0 GOARCH=arm GOARM=7 GOOS=linux GOWORK=off GOPROXY=off GOFLAGS=-buildvcs=false
go build -trimpath -ldflags="-s -w" -o "$g/lab/early" "$S/early_poc.go"
go build -trimpath -ldflags="-s -w" -o "$g/lab/ext2cat" "$S/ext2cat.go"
chmod 755 "$g/lab/early" "$g/lab/ext2cat"
(cd "$g" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --reproducible >"$W/poc.cpio")
ls -l "$W/poc.cpio" "$g/lab/"
