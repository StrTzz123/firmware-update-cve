# Keep factory init running without any intervention for the first 50 seconds.
sleep 50
snapshot sysv
echo '=== TI hardware and kernel modules ==='
ls -l /dev/cmem /dev/syslinkipc_Ipc /dev/mtd6 /dev/mem
cat /proc/modules
sleep 6
if ! netstat -lnt | grep -q ':80 '; then
  echo '=== delayed manual start: /opt/ipnc/boa -c /etc ==='
  ( cd /opt/ipnc || exit 1; ./boa -c /etc > /lab/boa.log 2>&1; echo "$?" >/lab/boa.rc ) &
fi
sleep 7
echo '=== manual Boa stdout + stderr ==='
cat /lab/boa.log
echo '=== manual Boa exit ==='
cat /lab/boa.rc
snapshot boa
# Limit the fallback HTTP document tree to HTML and static assets. No upload, no CGI.
mkdir -p /lab/static
cd /var/www || exit 1
for f in index.htm *.txt en/* tw/* zh/* css/* js/* img/* images/* bootjs/* fw_upgrade/*.htm fw_upgrade/css/* fw_upgrade/images/* fw_upgrade/fonts/* fw_upgrade/js/* fw_upgrade/js/*/*; do
  [ -f "$f" ] || continue
  case "$f" in
    *.htm|*.html|*.css|*.js|*.woff|*.woff2|*.ttf|*.png|*.jpg|*.gif|*.ico|*.txt|*.svg)
      case "$f" in */*) mkdir -p "/lab/static/${f%/*}" ;; esac
      ln -s "/var/www/$f" "/lab/static/$f" ;;
  esac
done
ln -s /var/www/index.htm /lab/static/index.html
echo '=== static-only: /usr/sbin/httpd -f -p 8080 -h /lab/static ==='
/usr/sbin/httpd -f -p 8080 -h /lab/static &
sleep 3
snapshot static
sleep 15
snapshot final
