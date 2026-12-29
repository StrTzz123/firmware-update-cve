#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B04-27 && bash out/commands.sh'
# Reproduction for this exact sample. Re-running replaces logs. README_run.md describes the initial run.
# The helper scripts and run artifacts reside in out/. No system packages are installed.
source "$HOME/lab_runs/B04-27/out/env.sh"
test ! -e "$W" && test ! -L "$W" || { echo "_work exists" >&2; exit 1; }
source "$O/cleanup.sh"
echo "fe8d636dbf2752ed7034eb0ded9ae3b9932cf286da5164bb144aef1dfb3a0f87  sample.fw" | sha256sum -c -
mkdir "$W"
trap b0427_cleanup EXIT
mkdir -p "$W"/{tmp,cache,config,images}
date -Is >out/start.txt
b0427_capture_qemu >out/qemu.before.txt
sha256sum sample.fw >out/sample.sha256
# Inspect and extract the three regular archive entries. Retain debugfs diagnostics.
cat emu_boot_probe.py >/dev/null
(cd "$HOME/IotAgentQemu" && "$P" "$B/emu_boot_probe.py" --help) > out/probe-help.txt 2>&1 || :
{ file sample.fw; cat out/sample.sha256; tar -tvf sample.fw; } > out/layout.txt
tar -xf sample.fw -C "$W/images" --no-same-owner -- uboot.img boot.img system.img
file "$W"/images/* >>out/layout.txt
mkdir "$W/rootfs"
debugfs -R "rdump / $W/rootfs" "$W/images/system.img" >out/unpack.log 2>&1
(cd "$W/rootfs" && find . -printf '%M %10s %p %l\n' | LC_ALL=C sort -k3) >>out/layout.txt
(
  cd "$W/rootfs"
  printf '\n--- system metadata ---\n'
  cat version etc/jetkvm-sku
  file init sbin/init oem/usr/bin/RkLunch.sh
  for x in bin/busybox usr/bin/rk_ota usr/bin/aserver sbin/dropbear; do
    printf '\n--- %s ---\n' "$x"
    file "$x"; readelf -h "$x"; readelf -A "$x"
  done
  printf '\n--- user data ---\n'
  ls -la userdata var/www
  for x in userdata/jetkvm/bin/jetkvm_app userdata/jetkvm/jetkvm_app.update; do file "$x"; done
) >>out/layout.txt
# The probe returns before writing --json for NoWebDaemon. Keep stdout verbatim.
rm -f -- out/boot.json out/boot.source
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-27/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json ~/lab_runs/B04-27/out/boot.json > ~/lab_runs/B04-27/out/boot.log 2>&1) || rc=$?
printf '%s\n' "$rc" >out/boot.exit
if [ ! -s out/boot.json ] && "$P" -m json.tool out/boot.log >/dev/null; then
  cp out/boot.log out/boot.json
  echo "JSON from stdout (probe exited before writing --json)" >out/boot.source
fi
cat out/boot.log
# Collect FIT and architecture evidence before adding any drivers to the unpacked copy.
KDIR="$HOME/datasets/kernels/arm_virt"
K="$KDIR/vmlinuz-6.1.0-50-armmp"
"$P" out/fit.py >out/fit.txt
{
  cat out/fit.txt
  file "$W"/images/{device.dtb,kernel}
  sha256sum "$W"/images/*.img
  strings "$W/rootfs/oem/usr/ko/rk_dvbm.ko" | grep '^vermagic='
  debugfs -R 'ls -l /userdata' "$W/images/system.img"
  debugfs -R 'ls -l /var/www' "$W/images/system.img"
  debugfs -R 'stat /userdata/jetkvm/bin/jetkvm_app' "$W/images/system.img"
} >>out/layout.txt 2>&1
{
  qemu-system-arm --version
  file "$K"
  sha256sum "$K" "$KDIR"/modules/{virtio_mmio,virtio_net,net_failover,failover,virtio_blk}.ko
  grep -E '^CONFIG_(VIRTIO=|VIRTIO_NET=|EXT4_FS=|VIRTIO_MMIO=|VIRTIO_BLK=|DEVTMPFS=|BLK_DEV_INITRD=|TMPFS=)' "$KDIR"/config-6.1.0-50-armmp
  ls -l "$KDIR/modules"
  qemu-system-arm -machine help
} >out/qemu-platform.txt
{
  for f in init etc/inittab etc/init.d/{rcS,S20linkmount,S21appinit} oem/usr/bin/{RkLunch.sh,dropbear.sh}; do
    printf '\n--- /%s ---\n' "$f"
    cat "$W/rootfs/$f"
  done
} >out/boot-scripts.txt
# Attempt A. FIT kernel on virt without a NIC. timeout waits for the child to exit.
mkdir "$W/rootfs/qemu-modules"
cp "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko "$W/rootfs/qemu-modules/"
install -m 0755 out/qemu-preinit "$W/rootfs/qemu-preinit"
(cd "$W/rootfs" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 2>"$O/cpio.log") | gzip -1 > "$W/rootfs.cpio.gz"
{
  echo 'QEMU virt, default QEMU DTB, original ARM zImage, same initramfs, NIC disabled'
  date -Is
} >out/vendor.status
rc=0
timeout -k 3s 15s qemu-system-arm -name B04-27-vendor -machine virt -cpu cortex-a7 -m 512M -smp 1 -accel tcg -nodefaults -no-user-config -display none -monitor none -serial stdio -nic none -no-reboot -kernel "$W/images/kernel" -initrd "$W/rootfs.cpio.gz" -append "earlycon=pl011,mmio32,0x09000000 console=ttyAMA0,115200 keep_bootcon loglevel=8 rdinit=/qemu-preinit panic=-1" </dev/null >out/vendor.console.log 2>out/vendor.stderr || rc=$?
echo "exit=$rc" >>out/vendor.status
date -Is >>out/vendor.status
wc -c out/vendor.console.log; tail -25 out/vendor.console.log; cat out/vendor.stderr
# Attempt B. Debian virt with an initramfs and loopback-only HTTP forwarding.
ram_rc=0
"$P" out/runvm.py ram >out/ram-run.log 2>&1 || ram_rc=$?
cat out/ram-run.log
echo "ram driver exit=$ram_rc"
tail -15 out/ram/console.log
cat out/ram/mounts.txt
head -2 out/ram/console.log
# Attempt C. Obtain exact matching ARM ext4 modules. Extract only into _work.
curl -q -fsSIL --connect-timeout 6 --max-time 15 https://deb.debian.org/debian/pool/main/l/linux/linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb >out/deb-check.log 2>&1 || :
cat out/deb-check.log
(
  set -e
  cd "$W"
  deb=linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb
  du_url="https://deb.debian.org/debian/pool/main/l/linux/$deb"
  echo "$du_url"
  curl -q -fsSL --retry 2 --connect-timeout 12 --max-time 105 --proto '=https' "$du_url" -o "$deb"
  echo "ddd1d8dd0c6beabb9eb96bcfab26549eb30c63331bae31de481ffae4af0e982a  $deb" | sha256sum -c -
  sha256sum "$deb"
  dpkg-deb -f "$deb" Package Version Architecture
  mkdir -p deb
  dpkg-deb --fsys-tarfile "$deb" | tar -x -C deb --no-same-owner --wildcards './boot/vmlinuz-*' '*/kernel/fs/ext4/ext4.ko' '*/kernel/fs/mbcache.ko' '*/kernel/fs/jbd2/jbd2.ko' '*/kernel/lib/crc16.ko' '*/kernel/crypto/crc32c_generic.ko' '*/kernel/drivers/virtio/virtio_mmio.ko'
  cmp deb/boot/vmlinuz-6.1.0-50-armmp "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
  echo "Packaged kernel matches local kernel"
  find deb -name '*.ko' -print | while read -r f; do
    sha256sum "$f"; strings "$f" | grep -E '^(vermagic|depends)='
  done
) >out/deb.log 2>&1
cat out/deb.log
"$P" - <<'PY' >out/vendor.kernel.txt
from pathlib import Path
import lzma, gzip, re
data=Path("_work/images/kernel").read_bytes()
z=data.rindex(b"\xfd7zXZ\x00")
im=lzma.LZMADecompressor().decompress(data[z:],max_length=64*1024*1024)
print("zImage XZ offset", hex(z), "expanded bytes",len(im))
for m in re.findall(rb"Linux version [^\x00\n]{5,500}",im):
    print(m.decode(errors="replace"))
pos=im.find(b"IKCFG_ST")
if pos>=0:
    config=gzip.decompress(im[pos+8:im.index(b"IKCFG_ED",pos)]).decode()
    for line in config.splitlines():
        if re.search(r"CONFIG_(ARCH_(ROCKCHIP|VIRT|MULTI_V7)|SERIAL_AMBA_PL011|ARM_ARCH_TIMER|ARM_GIC|SERIAL_EARLYCON|SERIAL_8250|BLK_DEV_INITRD|VIRTIO|IKCONFIG|CMDLINE|EXT4_FS|PHYS_OFFSET|AUTO_ZRELADDR|DEBUG_LL)\b",line): print(line)
else:
    print("No IKCFG_ST found")
for s in (b"linux,dummy-virt",b"arm,pl011",b"rockchip,rv1106",b"rockchip,rv1103",b"ttyFIQ",b"ttyAMA",b"virtio,mmio"):
    print(s,"literal count",im.count(s))
PY
# The original read-only image stays in images/. Only scratch copies are passed to QEMU.
(
  cd "$W"
  mkdir -p bootstrap/{newroot,sys,dev,proc,qemu-modules}
  cp -a rootfs/{init,bin,sbin,lib} bootstrap/
  cp -a rootfs/qemu-modules/*.ko bootstrap/qemu-modules/
  cp "$HOME/datasets/kernels/arm_virt/modules/virtio_blk.ko" bootstrap/qemu-modules/
  cp images/system.img system-copy.img
  cmp images/system.img system-copy.img
  truncate -s 64M system-copy.img
  truncate -s 64M userdata.img
  mke2fs -t ext4 -L userdata -F userdata.img
  dumpe2fs -h images/system.img
  dumpe2fs -h userdata.img
) >out/volumes.log 2>&1

(
  cd "$W"
  echo "ddd1d8dd0c6beabb9eb96bcfab26549eb30c63331bae31de481ffae4af0e982a  linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb" | sha256sum -c -
  mods=deb/lib/modules/6.1.0-50-armmp/kernel
  cmp "$mods/drivers/virtio/virtio_mmio.ko" bootstrap/qemu-modules/virtio_mmio.ko
  cp "$mods"/{fs/ext4/ext4,fs/mbcache,fs/jbd2/jbd2,lib/crc16,crypto/crc32c_generic}.ko bootstrap/qemu-modules/
  install -m 0755 "$O/disk-preinit" bootstrap/qemu-preinit
  cd bootstrap
  find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 2>"$O/cpio-disk.log" | gzip -1 > "$W/disk.cpio.gz"
)
disk_rc=0
"$P" out/runvm.py disk >out/disk-run.log 2>&1 || disk_rc=$?
echo "disk driver exit=$disk_rc"
cat out/disk-run.log
if (( ram_rc != 0 || disk_rc != 0 )); then echo 'Read the driver logs before comparing results.' >&2; exit 1; fi
# Validate logs, archive the main (disk) run, and check original input integrity.
{
  echo "--- Original system.img, after both guest boots (read-only verification) ---"
  sha256sum "$W/images/system.img"
  debugfs -R 'ls -l /userdata' "$W/images/system.img"
  debugfs -R 'stat /userdata/jetkvm/jetkvm_app.update' "$W/images/system.img"
  echo "--- Temporary data volume after poweroff ---"
  debugfs -R 'ls -l /' "$W/userdata.img"
  debugfs -R 'stat /jetkvm/bin/jetkvm_app' "$W/userdata.img"
  echo "--- Temporary system volume after poweroff ---"
  dumpe2fs -h "$W/system-copy.img" | grep -E '(Last mounted on|Block count|Block size|Filesystem state)'
} >out/storage-check.txt 2>&1
cat out/storage-check.txt
for name in console.log dmesg.log netstat.txt netstat-after.txt sockets.txt ps.txt ps-after.txt mounts.txt modules.txt network.txt identity.txt probes.txt; do
  cp "out/disk/$name" "out/$name"
  cmp "out/disk/$name" "out/$name"
done
sha256sum -c out/sample.sha256
grep -nE 'version magic|^chmod:|^/oem/usr/bin/RkLunch|^insmod:|^i2cget|^killall:|^ip:|probe of .*failed|^udhcpc: lease|/userdata type|switching to /dev|Power down' out/console.log >out/disk-events.txt
wc -c out/{probes.txt,console.log,layout.txt,netstat.txt}
# Regression check for the observations in README_run.md. The EXIT trap removes _work on any outcome.
"$P" out/check.py >out/result.json
cat out/result.json
