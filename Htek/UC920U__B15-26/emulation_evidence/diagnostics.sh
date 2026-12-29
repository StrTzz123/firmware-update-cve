#!/usr/bin/env bash
set -eu
{
   cd _work/rootfs
   sha256sum boot/uImage boot/dvf99-evb.dtb bin/busybox data/index.html data/content.cgi usr/bin/voip usr/bin/voip_daemon etc/rc5.d/S80hlscript css/cssload.sh
   echo '--- Boot, web and hardware dependencies ---'
   ls -l sbin/init usr/sbin/dropbear usr/bin/mini_httpd.conf etc/rc5.d
   if [ ! -e usr/sbin/dropbearmulti ]; then echo 'Missing link target usr/sbin/dropbearmulti'; fi
   grep -nE 'initdefault|sysinit|:5:wait:' etc/inittab
   grep -nE '(ubiattach|/dev/ubi1_0|sleep 0[.]1|^mount_rootfs_new$|^#? *(/usr/bin/voip|telnetd|inetd)|^ +/usr/bin/voip_daemon)' etc/rc5.d/S80hlscript
   grep -nE 'disable_css|8000000.css/(load|state)|while :|STATE.*loaded|app_dsp &' css/cssload.sh
   grep -nE 'gal_engine|defaultmode' etc/MiniGUI.cfg | head -3
   grep -nE '^(dir|host|port|cgipat)=' usr/bin/mini_httpd.conf
   grep -an 'frame src' data/index.html
   for f in usr/bin/voip_daemon usr/bin/voip data/content.cgi; do
       echo "--- $f ---"; readelf -d "$f" |grep NEEDED
   done
} >out/startup.txt
