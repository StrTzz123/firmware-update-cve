#!/usr/bin/env bash
# build_lab.sh <lab_dir> <firmware.tar.gz>
# Rebuilds the B08-18 lab base (rootfs tree + Debian runtime pieces) inside the report scratch
# directory. Same procedure as the Codex pass (~/lab_runs/B08-18/out/commands.sh), minus the
# initial probe and VM launch. The firmware file is only read.
set -euo pipefail
umask 022
LAB="$1"
FW="$2"
mkdir -p "$LAB"
cd "$LAB"
exec > >(tee -a "$LAB/build.log") 2>&1
date -Is
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export RUN=$PWD
mkdir -p _work/tmp _work/cache
export TMPDIR=$PWD/_work/tmp XDG_CACHE_HOME=$PWD/_work/cache PYTHONDONTWRITEBYTECODE=1
cp "$FW" sample.fw
cp ~/lab_runs/B08-18/out/debs.sha256 .
echo "863313bfc8aa65ffbcd7b51f4c4477716a3516dad5c1dcf46b5760f9c3a8a6e8  sample.fw" > sample.sha256
sha256sum -c sample.sha256

# ---- vendor package (same steps as the Codex pass) ----
mkdir -p _work/package
tar -xzf sample.fw -C _work/package --no-same-owner --no-same-permissions package dagpkgark.ldf
tail -c +49 _work/package/dagpkgark.ldf > _work/payload.gz
gzip -dc _work/payload.gz > _work/payload
mkdir -p _work/rootfs
tar -xf _work/payload --no-same-owner --no-same-permissions -C _work/rootfs
( cd _work/rootfs
    for pair in firmware:app web:web.tar; do
        tail -c +49 "${pair%:*}" | gzip -dc > "../${pair#*:}"
    done )
r="$RUN/_work/rootfs"
mkdir -p "$r"/{tmp/web,bin,sbin,lib,flash/apps,flash/modules,flash/scripts,backup/apps,userfs,usr/sbin,etc/config}
mkdir "$r"/flash/apps/package
mv "$r"/*.* "$r"/flash/apps/package/
find "$r" -maxdepth 1 -type f -exec mv -t "$r/flash/apps/package/" {} +
p="$r/flash/apps/package"
cp "$p"/{libcodecarm.so,libjson-c.so.2,libnats.so,libpcmapi.rk3308.ag.so} "$r"/lib/
ln -s libnats.so "$r"/lib/libnats.so.3.9
cp "$p"/{board_sync,boardlog,devinfo_iad} "$r"/bin/
cp "$p"/*.ko "$r"/flash/modules/
cp "$p"/{*.sh,*.script} "$r"/flash/scripts/
cp "$p"/rc.start "$r"/flash/rc.start
cp "$p"/startapp "$r"/flash/apps/startapp.sh
cp "$p"/{board_sync,monapp,gnatsd.conf,libnats.so,libjson-c.so.2} "$r"/backup/apps/
cp "$p"/{log.json,cdrsrv.json} "$r"/userfs/
cp "$p"/config_default "$r"/userfs/config
cp "$p"/config_default "$r"/userfs/config_bak
install -m 755 _work/app "$r/tmp/app"
tar -xf _work/web.tar -C "$r/tmp/web"
sha256sum _work/app "$r/tmp/app" "$p/rc.start" "$r/flash/rc.start" "$p/startapp" "$r/flash/apps/startapp.sh"

# ---- runtime packages (unpacked under _work only, never installed on the host) ----
mkdir -p _work/debs _work/debroot
(
    cd _work/debs
    for path in b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armhf.deb g/glibc/libc6_2.31-13+deb11u11_armhf.deb o/openssl/libssl1.1_1.1.1w-0+deb11u1_armhf.deb g/gcc-10/libgcc-s1_10.2.1-6_armhf.deb l/linux/linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb; do
        name=${path##*/}
        curl -q -fsSL --max-time 240 --retry 2 "https://deb.debian.org/debian/pool/main/$path" -o "$name"
        grep -F "  $name" "$RUN/debs.sha256" | sha256sum -c -
        dpkg-deb -f "$name" Package Architecture Version
        sha256sum "$name"
    done
)
for name in busybox-static_1.35.0-4+deb12u1+b1_armhf.deb libc6_2.31-13+deb11u11_armhf.deb libssl1.1_1.1.1w-0+deb11u1_armhf.deb libgcc-s1_10.2.1-6_armhf.deb; do
    dpkg-deb -x "_work/debs/$name" _work/debroot
done
dpkg-deb --fsys-tarfile _work/debs/linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb | tar -x -C _work/debroot -f - \
    ./lib/modules/6.1.0-50-armmp/kernel/drivers/watchdog/softdog.ko ./boot/vmlinuz-6.1.0-50-armmp
cmp _work/debroot/boot/vmlinuz-6.1.0-50-armmp "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
cp _work/debroot/lib/modules/6.1.0-50-armmp/kernel/drivers/watchdog/softdog.ko _work/softdog.ko
sha256sum _work/softdog.ko

k="$HOME/datasets/kernels/arm_virt"
r="$RUN/_work/rootfs"
p="$r/flash/apps/package"
mkdir -p "$r"/{dev,proc,sys,run,root,lab/compat,usr/bin,usr/lib,dev/pts,dev/shm,var/log,var/run,var/tmp,log,data,flash/etc,etc/ppp,etc/init.d,backup/scripts,etc/cli,mnt}
cp _work/debroot/bin/busybox "$r/bin/"
ln -s busybox "$r/bin/sh"
cp -a _work/debroot/lib/arm-linux-gnueabihf/*.so* "$r/lib/"
cp -a _work/debroot/usr/lib/arm-linux-gnueabihf/lib{crypto,ssl}.so.1.1 "$r/lib/"
cp "$k"/modules/{virtio_mmio,virtio-rng,virtio_net,failover,net_failover,virtio_blk}.ko "$r/lab/"
cp _work/softdog.ko "$r/lab/"
cp "$p"/{ip-up,ip-down,ipv6-up,ipv6-down,options.pppoe.ipv4,options.pppoe.ipv6} "$r/flash/scripts/"
cp "$p"/{libcodecarm.so,libpcmapi.rk3308.ag.so,devinfo_iad} "$r/flash/apps/"
printf '127.0.0.1 localhost\n' > "$r/etc/hosts"
printf 'root:x:0:0:root:/root:/bin/sh\n' > "$r/etc/passwd"
printf 'root:x:0:\n' > "$r/etc/group"
touch "$r/etc/sysctl.conf"
touch "$r/flash/scripts/network.cfg"

# Supplemental DSOs: SONAME-only placeholders for three dependency names that the package does
# not ship (same as the Codex pass). All real imports of app are satisfied by libcodecarm.so.
( cd _work
  readelf -Ws app | awk '$7=="UND" && NF>=8 && $8 !~ /@/ && $5!="WEAK" {print $8}' | LC_ALL=C sort -u > imports
  readelf -Ws rootfs/lib/libcodecarm.so | awk '$7!="UND" && NF>=8 {print $8}' | LC_ALL=C sort -u > exports
  LC_ALL=C comm -23 imports exports > unaccounted
  echo 'Global unversioned imports in app and how many are absent from libcodecarm.so'
  wc -l imports unaccounted
  test ! -s unaccounted
  for name in libubox.so libuci.so libspiarm.so; do
      clang --target=arm-linux-gnueabihf -march=armv7-a -mfloat-abi=hard -mfpu=vfpv3-d16 -nostdlib -fuse-ld=lld -x c /dev/null -shared -Wl,-soname,"$name" -o "$r/lab/compat/$name"
  done
  qemu-system-arm --version | head -1
  sha256sum "$k"/vmlinuz-6.1.0-50-armmp "$r"/lab/*.ko
)
echo "=== vendor files under test (sha256) ==="
sha256sum "$r/flash/rc.start" "$r/flash/apps/startapp.sh" "$r/tmp/app"
date -Is
echo BUILD_DONE
