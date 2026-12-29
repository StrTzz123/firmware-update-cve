#!/bin/bash
set -euo pipefail
mkdir -p _work/overlay
install -m 755 out/init _work/overlay/init
install -m 755 out/guest.sh _work/overlay/guest.sh
bash -n out/guest.sh
{
 cat _work/base.zst
 n=$(stat -c%s _work/base.zst)
 head -c $(( (4-n%4)%4 )) /dev/zero
 (cd _work/overlay; printf 'init\nguest.sh\n' | cpio -o -H newc -R 0:0 --quiet)
} > _work/guest.cpio
