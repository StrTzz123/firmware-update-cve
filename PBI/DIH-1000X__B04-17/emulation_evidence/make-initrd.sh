#!/bin/bash
set -euo pipefail
mkdir -p _work/overlay
install -m 755 out/init _work/overlay/init
install -m 755 out/guest.sh _work/overlay/guest.sh
install -m 755 out/lab-time _work/overlay/lab-time
install -m 644 /usr/share/zoneinfo/Asia/Shanghai _work/overlay/zone-shanghai
bash -n out/guest.sh
bash -n out/lab-time
{
 cat _work/base.zst
 n=$(stat -c%s _work/base.zst)
 head -c $(( (4-n%4)%4 )) /dev/zero
 (cd _work/overlay; printf 'init\nguest.sh\nlab-time\nzone-shanghai\n' | cpio -o -H newc -R 0:0 --quiet)
} > _work/guest.cpio
