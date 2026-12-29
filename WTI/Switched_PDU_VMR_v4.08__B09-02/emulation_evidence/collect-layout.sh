#!/usr/bin/env bash
set -euo pipefail
cd "$W/rootfs"
{
    for f in etc/inittab etc/init.d/rcS etc/init.d/rmnologin etc/init.d/webs usr/local/apache2/conf/httpd.conf; do
        echo "--- $f ---"
        grep -nE '^(id:|si:|l3:|exec /etc|[[:space:]]*(/bin/(server|login|detectsw|small6_watchdog)|/etc/init.d/wtifsmount|/\./bin/lt-httpd|ifconfig eth|if \[ \$\? == 0|#?Listen|DocumentRoot|ServerRoot|AuthType |Require valid-user))' "$f" || :
    done
    ls -l sbin bin/init etc/rc3.d/S99rmnologin
    echo "--- firmware binaries ---"
    sha256sum bin/{init-arm,busybox,lt-httpd,server}
    echo "Regular files (excluding lab)"
    find . -type f ! -path './lab/*' -printf 'regular\n' | wc -l
    echo "Symlinks (excluding lab)"
    find . -type l ! -path './lab/*' -printf 'symlink\n' | wc -l
} >"$OUT/startup.txt"
