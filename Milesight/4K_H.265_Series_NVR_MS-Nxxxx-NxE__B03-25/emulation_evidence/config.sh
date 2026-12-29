set -eu
cd _work/rootfs
ls -ld etc sbin/init usr/sbin/httpd opt/app/bin/main
for f in init etc/inittab etc/init.d/rcS etc/init.d/S05_SysInit etc/init.d/S90app usr/local/bin/vg_boot.sh opt/app/start_app.sh etc/boa/boa.conf opt/app/nginx/conf/nginx.conf; do
   printf '\n--- /%s ---\n' "$f"
   grep -vE '^([[:space:]]*#|[[:space:]]*$)' "$f"
done
printf '\n--- /etc/profile_prjcfg ---\n'
grep -E '^export (MODEL|NVT_ROOTFS_|NVT_CFG_KERNEL|EMBMEM=|NVT_ETHERNET=)' etc/profile_prjcfg
printf '\n--- /opt/app/msdb.db (factory network settings only) ---\n'
python - <<'PY'
import sqlite3
db=sqlite3.connect('file:opt/app/msdb.db?immutable=1',uri=True)
print(db.execute('select lan1_ip_address,lan1_netmask,lan2_ip_address,lan2_netmask from network').fetchone())
PY
printf '\n--- files for HTTP body comparison ---\n'
sha256sum opt/app/www/webfile/html/{index,home}.html
