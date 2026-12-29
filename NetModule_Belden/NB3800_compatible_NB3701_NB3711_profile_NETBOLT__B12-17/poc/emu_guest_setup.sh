#!/bin/sh
# B12-17 emulation helper - runs INSIDE the QEMU guest as root (serial console).
# Consolidated transcript of the guest-side steps that were run one by one during the
# verification. The vendor dropbear / swupdate binaries are NOT modified.
#
# A. SSH server through the vendor init script
mkdir -p /tmp/dropbear /var/lock
dropbearkey -t rsa -f /tmp/dropbear/dropbear_rsa_host_key
dropbearkey -t ed25519 -f /tmp/dropbear/dropbear_ed25519_host_key
# the harness mounts /etc read-only; a real device generates the host keys at first boot
mount -t tmpfs tmpfs /etc/dropbear
cp /tmp/dropbear/dropbear_* /etc/dropbear/
# /etc/default/system-info is produced at boot by S030 from the system-info.ko module,
# which cannot be loaded on the 6.1 emulation kernel -> placeholder so the init script runs
mkdir -p /tmp/etcdef && cp -a /etc/default/. /tmp/etcdef/
mount -t tmpfs tmpfs /etc/default && cp -a /tmp/etcdef/. /etc/default/
echo "# placeholder: S030system-info cannot run in emulation" > /etc/default/system-info
# -> "dropbear -p 22 -T 10 -B" (from the shipped /etc/default/dropbear)
/etc/init.d/dropbear start
# PTY support for `ssh -tt`
/bin/mount -o remount,rw /dev
mkdir -p /dev/pts && /bin/mount -t devpts devpts /dev/pts
#
# B. chroot for swupdate: real /lib /usr /etc /bin /sbin /dev /tmp bind-mounted, a
#    plain-directory /proc with a synthetic /proc/sysinfo (values taken from the image's
#    own metadata tags) and the real /logic/release-info from the LOGIC payload.
J=/tmp/jail
B=/ro_verifier/busd
mkdir -p $J/proc/sysinfo/partitions/root0 $J/proc/sysinfo/partitions/root1
mkdir -p $J/proc/sysinfo/bd/0 $J/logic $J/var $J/mnt/swupdate
for d in lib usr etc bin sbin dev tmp; do
  mkdir -p $J/$d
  $B --mount-bind /$d:$J/$d
done
$B --mount-tmpfs $J/var:mode=0755
mkdir -p $J/var/lock
S=$J/proc/sysinfo
echo active > $S/partitions/root0/flags
echo inactive > $S/partitions/root1/flags
echo 14 > $S/nbhw                      # any value mapping to two root partitions (14/17/18)
echo 5.0.0.100 > $S/releaseVersion
echo 20260731083109 > $S/releaseDate
echo NETBOLT > $S/nbswProfile
echo 5.0.0.100 > $S/ubootVersion
echo 5.0.0.100 > $S/splVersion
echo NETBOLT > $S/bd/0/prod_compatibility
echo 3800 > $S/bd/0/prod_name
cat /proc/cmdline > $J/proc/cmdline
# served by the host driver (poc/emu_driver.py --serve): real release-info of the LOGIC tag
wget -q -O $J/logic/release-info http://192.168.0.2:43319/release-info
# usage (from the host, over the passwordless SSH session):
#   chroot /tmp/jail /usr/bin/swupdate -v /tmp/final.img        -> "Image is not signed!" rc=10
#   chroot /tmp/jail /usr/bin/swupdate -f -v /tmp/final.img     -> "Forcing installation ..."
