#!/bin/bash
set -euo pipefail
cd "$LAB/_work"
G=$PWD/guest
mkdir -p "$G"/{bin,sbin,dev,proc,sys,run,lib,root,tmp,opt,usr/bin,usr/sbin,usr/lib,userfs,backup/{apps,scripts,var},var/{run,log,tmp},flash/{etc,apps/package,modules,scripts},etc/{cli,ppp},kmods}
install -m 755 runtime/bin/busybox "$G/bin/"
ln -s busybox "$G/bin/sh"
install -m 755 runtime/usr/bin/strace "$G/bin/"
cp -L runtime/lib/arm-linux-gnueabihf/*.so* "$G/lib/"
cp -L runtime/usr/lib/arm-linux-gnueabihf/lib{ssl,crypto}.so.1.0.0 "$G/lib/"
cp "$HOME"/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko "$G/kmods/"
echo 'root:x:0:0:root:/root:/bin/sh' > "$G/etc/passwd"
echo 'root:x:0:' > "$G/etc/group"
echo '127.0.0.1 localhost' > "$G/etc/hosts"
# Use the installation destinations in upgrade.sh. Retain the original archive tree separately.
D="$G/flash/apps/package"
cp -a rootfs/. "$D/"
cp "$D/startapp" "$G/flash/apps/startapp.sh"
mv "$D/startdsp" "$G/flash/apps/startdsp.sh"
mv "$D/rc.start" "$G/flash/etc/"
mv "$D/"*.ko "$G/flash/modules/"
mv "$D/"{voice_dsp.ini,libcodecarm.so,libpcmapi.rk3308.ag.so,openvpn.sh} "$G/flash/apps/"
mv "$D/"{network.sh,control_pppoe.sh,data_udhcpc.script,dhcp_protect.sh,dhcpv6.sh,ip-up,ipv4_udhcpc.script,ipv6-up,odhcp6c-update,pon,pppoe,pptp.sh,udhcpd.conf} "$G/flash/scripts/"
mv "$D/"options.pppoe.ipv* "$G/backup/scripts/"
mv "$D/"tr069_ca_*.crt "$G/backup/apps/"
mv "$D/cli.lua" "$G/etc/cli/"
cp "$G/flash/apps/libcodecarm.so" "$G/lib/"
install -m 755 firmware.bin "$G/opt/app.reference"
install -m 755 "$LAB/out/guest-init.sh" "$G/init"
# This is only a reader for the two payloads from this sample, never an upgrade installer.
cat > "$G/flash/apps/unzipapp" <<'READER'
#!/bin/sh
case "$1:$2" in
  /flash/apps/package/firmware:/tmp/app.gz|/flash/apps/package/web:/tmp/web.gz)
    tail -c +49 "$1" > "$2" ;;
  *) exit 2 ;;
esac
READER
chmod 755 "$G/flash/apps/unzipapp"
