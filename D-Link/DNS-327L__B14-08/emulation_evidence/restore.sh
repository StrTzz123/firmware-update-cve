#!/usr/bin/env bash
set -eu
# Restore archive permissions inside a private work directory.
(umask 000
 unsquashfs -processors 3 -no-progress -o 2048 -d _work/stock _work/usr.sqfs
 mkdir -m 700 _work/stock-config
 tar --no-same-owner -xpf _work/extra -C _work/stock-config
)
r=_work/rootfs
mv "$r/usr/local/modules" _work/probe-squash
mv _work/stock "$r/usr/local/modules"
mv "$r/usr/local/config" _work/probe-config
mv _work/stock-config/default "$r/usr/local/config"
{
 echo '== original SquashFS modes (restored for manual VM, above probe tree extracted with umask 077) =='
 unsquashfs -o 2048 -ll _work/usr.sqfs
 echo '== reference files =='
 sha256sum "$r/usr/local/modules/web/pages/login.html" "$r/usr/local/modules/sbin/lighttpd" "$r/usr/local/modules/script/system_init" "$r/etc/rc.sh" "$r/etc/inittab" "$r/usr/local/config/config.xml"
} >> out/layout.txt
