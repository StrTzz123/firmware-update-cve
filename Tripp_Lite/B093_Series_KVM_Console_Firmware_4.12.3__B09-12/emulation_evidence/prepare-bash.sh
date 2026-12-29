#!/usr/bin/env bash
set -euo pipefail
# Optional second boot only. All changes are to the fresh, disposable rootfs.
cd "$W/rootfs"
cp etc/rc "$W/rc.orig"
sed -i 's|MODEL=$MODEL sh /etc/scripts/migrate$|MODEL=$MODEL /bin/bash /etc/scripts/migrate|' etc/rc
diff -u --label orig/etc/rc --label guest/etc/rc "$W/rc.orig" etc/rc >"$O/rc.diff" || [[ $? == 1 ]]
grep -Fq 'MODEL=$MODEL /bin/bash /etc/scripts/migrate' etc/rc
# Pick the virtio serial device regardless of the virtio bus index.
sed -i '/^if \[ -c \/dev\/vport0p1 /,$d' "$O/init"
cat >>"$O/init" <<'EOF'
set -- /dev/vport*p1
if [ -c "$1" ]; then exec 3>"$1"; else exec 3>/dev/console; fi
/bin/sh /lab/watch </dev/null >&3 2>&1 3>&- &
exec 3>&-
sleep 1
umount -l /dev
echo '[B09-12] exec firmware /bin/init'
exec /bin/init
EOF
sed -i 's/ip -4 addr show/ip addr show/;s/sleep 3/sleep 5/' "$O/watch"
sed -i '/^while :; do/i\echo "=== interpreter check ==="\n/bin/sh -n /etc/scripts/migrate; echo "sh -n rc=$?"\n/bin/bash -n /etc/scripts/migrate; echo "bash -n rc=$?"\nif [ ! -e /dev/fd ]; then ln -s /proc/self/fd /dev/fd \&\& echo "[B09-12] added /dev/fd"; fi' "$O/watch"
sed -i '/^    echo .=== END SNAP/i\    if [ -f /etc/config/migrate/https.005 ]; then\n        echo "last marker: https.005"\n        [ -L /etc/config/openssl.cnf ] \&\& echo "openssl.cnf symlink exists"\n        config -g config.version\n    fi' "$O/watch"
