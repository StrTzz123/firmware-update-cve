#!/usr/bin/env bash
set -eu
mv _work/ram _work/rootfs
r=_work/rootfs
rmdir "$r/usr/local/modules"
mv _work/sq "$r/usr/local/modules"
cp -a _work/factory/default/. "$r/usr/local/config/"
{
 cat out/sample.before.sha256 out/archive.log out/unpack.log out/squashfs.log
 echo '===== firmware file types and ELF headers ====='
 for p in bin/busybox sbin/init usr/sbin/chk_image usr/local/modules/{sbin/{xmldb,lighttpd,lighttpd-angel},bin/{netstat,php-cgi},usrsbin/{system_daemon,lighty_ssl}}; do
    file "$r/$p"
    readelf -h "$r/$p"
 done
 echo '===== pre-boot layout: ext2 + /usr/local/modules (sqfs) + /usr/local/config (factory tar) ====='
 ( cd "$r"; LC_ALL=C find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3 )
 echo '===== factory tar ====='
 cat out/extra.list
} >out/layout.txt 2>&1
