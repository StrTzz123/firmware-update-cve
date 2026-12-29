#!/usr/bin/env bash
set -eu
cat "$OUT/sample.txt" "$OUT/binwalk.txt"
file _work/firmware.zImage _work/root.jffs2
cd _work/rootfs
echo '== Extracted tree (host modes, bytes, path, symlink target) =='
find . -printf '%M %10s %p %l\n' | LC_ALL=C sort -k3
echo "Total entries excluding .: $(find . -mindepth 1 -printf . | wc -c)"
echo '== Entry points and ARM binaries =='
ls -l sbin/init bin/sh linuxrc
for f in bin/busybox lib/ld-uClibc-0.9.33.2.so home/{v600_hi3516a,lighttpd/sbin/lighttpd,thttpd,upgrade,arm_upgrade,net_command_main,deamon_9022,HikServer,auto_mac,gpio_init_v600,dhcp_api} home/www/cgi-bin/*; do
    test -f "$f" && test ! -L "$f" || continue
    file "$f"
    if readelf -h "$f" 2>/dev/null; then
        readelf -l "$f" | grep 'interpreter' || :
        readelf -d "$f" | grep NEEDED || :
        readelf -A "$f" | grep -E 'CPU_|VFP|FP_arch' || :
    fi
done
echo '== Additional program unpacked by vhd_start.sh from home/nvt.tar.bz2 =='
python - <<'PY'
import pathlib,tarfile
with tarfile.open('home/nvt.tar.bz2') as f:
    m=f.getmember('nvt')
    assert m.isfile() and m.size==6338752
    pathlib.Path('../nvt').write_bytes(f.extractfile(m).read())
PY
file ../nvt
readelf -h ../nvt
echo '== JFFS2 runtime socket omitted from extracted tree =='
grep '^skipping ' "$OUT/unpack.log" || :
