#!/usr/bin/env bash
# Build the RAM-only initramfs for the B05-18 PoC: Debian armel busybox + glibc, the vendor /mnt/mtd
# update tree from the firmware zip, three entry-stub copies of ipc_server and the crafted package.
# usage: build.sh <firmware.zip> <workdir>        (workdir/_work/guest + workdir/_work/rootfs.cpio.gz)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
FW=$1
W=$2
PY=$HOME/.conda/envs/iotverify/bin/python
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
mkdir -p "$W/_work" "$W/out"
W=$(cd "$W" && pwd)                                  # absolute: the script changes directory below
cd "$W/_work"
rm -rf guest x
mkdir -p guest out
# 1) vendor update tree
"$PY" -I "$HERE/../unpack.py" "$FW" x > out/unpack.log 2>&1
IPC=$PWD/x/rootfs/mnt/mtd/ipc
# 2) Debian armel runtime (hash-checked, only extracted)
cp "$HERE"/packages.urls "$HERE"/packages.sha256 "$W/out/"
bash "$HERE/deps.sh" "$W" > out/deps.log 2>&1      # -> $W/_work/deb, $W/_work/libs
# 3) crafted package + tokens
"$PY" -I "$HERE/../make_poc_pkg.py" "$PWD/poc_update.pkg" "$PWD/token.forged" > out/poc_pkg.log
"$PY" -I "$HERE/../make_poc_pkg.py" "$PWD/poc_update_badflag.pkg" "$PWD/token.badflag" --flag 0x46567869 >> out/poc_pkg.log
PKG=$(echo x/*/update.pkg)
tail -c 128 "$PKG" > token.vendor
"$PY" -I "$HERE/make_verify_harness.py" "$IPC/tmpfs/ipc_server" "$PWD" \
    "vendor=$PWD/token.vendor" "forged=$PWD/token.forged" "badflag=$PWD/token.badflag" > out/harness.log 2>&1
"$PY" -I "$HERE/make_web_labhook.py" "$IPC/tmpfs/ipc_server" "$PWD/ipc_server.web" >> out/harness.log 2>&1
cat out/harness.log
# 4) guest root
R=guest
mkdir -p "$R"/{bin,dev,proc,sys,lib,etc,sbin,usr/bin,usr/sbin,usr/lib,tmp,run,root,var/run,var/log,lab}
cp -a x/rootfs/mnt "$R/mnt"                    # -> guest/mnt/mtd (vendor update tree)
cp -a x/default/mnt/mtd/ipc/. "$R/mnt/mtd/ipc/"   # factory default configuration (config_default.zip)
K=$HOME/datasets/kernels/arm_virt/modules
mkdir -p "$R/lib/modules"
cp "$K"/{failover,net_failover,virtio_mmio,virtio_net}.ko "$R/lib/modules/"   # only used by labmode=web
cp libs/bin/busybox "$R/bin/"
ln -s busybox "$R/bin/sh"
cp libs/lib/arm-linux-gnueabi/{ld-linux.so.3,libc.so.6,libm.so.6,libpthread.so.0,libdl.so.2,libgcc_s.so.1,librt.so.1,libresolv.so.2,libnss_files.so.2} "$R/lib/"
cp libs/usr/lib/arm-linux-gnueabi/lib{ssl,crypto}.so.1.0.0 "$R/lib/"
cp "$R"/mnt/mtd/ipc/{libiniparser.so,libNetLib.so} "$R/lib/"
cp "$R"/mnt/mtd/ipc/firmware.ini.new "$R"/mnt/mtd/ipc/firmware.ini
echo '127.0.0.1 localhost' > "$R/etc/hosts"
echo 'root:x:0:0:root:/root:/bin/sh' > "$R/etc/passwd"
echo 'root:x:0:' > "$R/etc/group"
chmod 755 "$R"/mnt/mtd/ipc/tmpfs/{ipc_server,onvif} "$R"/mnt/mtd/ipc/upgrade "$R"/mnt/mtd/ipc/*.sh
# 5) PoC payloads (vendor binaries stay unmodified: installer, allexit.sh)
chmod 755 ipc_server.vfy.vendor ipc_server.vfy.forged ipc_server.vfy.badflag ipc_server.web
cp ipc_server.vfy.vendor ipc_server.vfy.forged ipc_server.vfy.badflag ipc_server.web poc_update.pkg poc_update_badflag.pkg token.forged "$R/lab/"
cp "$HERE/guest-init.sh" "$R/init"
chmod 755 "$R/init"
# 6) initramfs
(cd "$R" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1n) > rootfs.cpio.gz
sha256sum rootfs.cpio.gz "$R/mnt/mtd/ipc/upgrade" "$R/mnt/mtd/ipc/allexit.sh"
ls -l "$R/lab"
echo BUILD_OK
