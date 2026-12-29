set -eu
export LC_ALL=C
cat "$O/sha256.before"
7z l sample.fw
7z l _work/pkg/userdata/upgrade.img
file _work/pkg/dev/* _work/upgrade/dev/* _work/upgrade/userdata/*.img_s _work/*.img 
sha256sum _work/pkg/dev/RECOVER _work/upgrade/dev/KERNEL
tail -c +65 _work/upgrade/dev/KERNEL | xz -dc >_work/Image
file _work/Image
strings _work/Image | grep -m1 -E '^Linux version ' || :
echo "=== Main components: file, readelf -h, NEEDED ==="
for f in _work/rootfs/bin/busybox _work/customer/{vhd_app,upgrade,arm_upgrade,loadNetwork,nvt,lighttpd/sbin/lighttpd,www/cgi-bin/fastcgi*} _work/rootfs-recovery/bin/busybox _work/upgrade/userdata/hsi/hive/hive; do
  [ -f "$f" ] && [ ! -L "$f" ] || continue
  file "$f"
  file -b "$f" | grep -q "^ELF " || continue
  readelf -h "$f"
  readelf -d "$f" | grep NEEDED || :
done
echo "=== Files, by partition (type, mode, bytes, path, link) ==="
find _work/{pkg,upgrade,rootfs,rootfs-recovery,customer,miservice,data_ext} -printf '%y %m %s %p -> %l\n' | sort -k4,4
