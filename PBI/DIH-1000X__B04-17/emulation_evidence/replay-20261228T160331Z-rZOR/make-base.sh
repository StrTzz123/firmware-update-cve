#!/bin/bash
set -euo pipefail
r=$PWD/_work/rootfs
# Keep OS packages in a separate tree. Only the newc copies are merged in the guest.
o=$PWD/_work/os
mkdir -p "$o"/{dev,sys,proc,run,run/mysqld,tmp,root,etc/rc.d,usr/log,usr/local/bin,home,dev/pts,var/{tmp,lib/mysql,log,run},opt,usr/local/share/fonts,bin,sbin}
chmod 1777 "$o"/{tmp,var/tmp}
ln -sf bash "$o/bin/sh"
printf 'root:x:0:0:root:/root:/bin/bash\nmysql:x:101:101:MySQL:/var/lib/mysql:/bin/false\nnobody:x:65534:65534:nobody:/:/bin/false\n' > "$o/etc/passwd"
printf 'root:x:0:\nmysql:x:101:\nnogroup:x:65534:\n' > "$o/etc/group"
printf '127.0.0.1 localhost\n10.0.2.15 lab6000v\n::1 localhost ip6-localhost\n' > "$o/etc/hosts"
printf 'hosts: files\npasswd: files\ngroup: files\n' > "$o/etc/nsswitch.conf"
printf 'lab6000v\n' > "$o/etc/hostname"
touch "$o/etc/rc.d/rc.local"
ln -sf /usr/tomcat/webapps/6000V/WEB-INF/classes/simhei.ttf "$o/usr/local/share/fonts/simhei.ttf"
for src in "$o" "$r"; do
    ( cd "$src"; find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc -R 0:0 --quiet )
done | zstd -q -T2 -2 -f -o _work/base.zst
ls -l _work/base.zst
sha256sum _work/kernel/boot/vmlinuz* "$r/usr/tomcat/webapps/6000V/css/base.css"
