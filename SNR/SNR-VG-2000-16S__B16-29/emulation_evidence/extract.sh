#!/bin/bash
set -euo pipefail
cd "$LAB"
mkdir -p _work/{outer,rootfs,web}
gzip -dc sample.fw > _work/payload
tar --no-same-owner --no-same-permissions -xf _work/payload -C _work/outer
tail -c +49 _work/outer/snrpkgark.ldf | gzip -dc > _work/inner.tar
tar --no-same-owner --no-same-permissions -xf _work/inner.tar -C _work/rootfs
for f in firmware web; do tail -c +49 "_work/rootfs/$f" | gzip -dc > "_work/$f.bin"; done
gzip -dc _work/rootfs/upgrade > _work/upgrade.sh
tar --no-same-owner --no-same-permissions -xf _work/web.bin -C _work/web
{
 date -u; hostname; cat out/sample.sha256; file sample.fw _work/payload _work/outer/* _work/inner.tar
 tar tvf _work/payload
 binwalk _work/outer/snrpkgark.ldf _work/rootfs/firmware _work/rootfs/web
 tar tvf _work/inner.tar
 file _work/rootfs/*
 echo '--- firmware +0x30 -> gzip -dc -> /tmp/app (see startapp) ---'
 file _work/firmware.bin _work/upgrade.sh _work/web.bin
 sha256sum _work/firmware.bin
 readelf -h _work/firmware.bin
 readelf -A _work/firmware.bin
 readelf -l _work/firmware.bin | grep interpreter
 readelf -d _work/firmware.bin | grep NEEDED
 for f in _work/rootfs/*.ko; do echo "$f"; strings "$f" | grep '^vermagic'; done
 echo '--- /tmp/web ---'; tar tvf _work/web.bin
} > out/layout.txt 2>&1
