#!/bin/bash
set -e
source "$HOME/lab_runs/B08-19/out/environment.sh"
(
cd _work/rootfs
echo '=== Selected startup and configuration lines (source file and original line number) ==='
grep -nH -e sysinit -e respawn etc/inittab
grep -nH -e 'for i in' -e '! -f' -e '[$]i start' etc/init.d/rcS
grep -nH -E '^([[:space:]]*mount|insmod /app/driver/configdev)' etc/init.d/S09_dphone_init
grep -nH -E 'init.sh|app.sh|pmonitor|tools.sh' etc/init.d/S81phone basic/scripts/init.sh app/scripts/app.sh
grep -nH -E '^([^#]*)(server_root|server.document-root|index-file|include "/config)' app/config/web/lighttpd.conf
grep -anH -E '^([[:blank:]]*)(server\.bind|server\.port|\$SERVER|ssl\.engine)' etc/Web/lighttp/custom_new.conf
grep -nH -E '^[[:space:]]*(fastcgi.server|\(\( "host"|"bin-path"|"port")' app/config/web/conf.d/fastcgi.conf
grep -nH -E 'location.replace' app/resources/www/htdocs/index.html
grep -nH -E '^CONFIG_(MTD|JFFS2_FS|OVERLAY_FS|VIRTIO_MMIO|VIRTIO_NET|IP_NF_IPTABLES)=' "$HOME"/datasets/kernels/arm_virt/config-6.1.0-50-armmp
) >out/startup-evidence.txt
