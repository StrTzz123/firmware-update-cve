#!/lab/busybox sh
# B02-15 PoC observer (run 3: vendor boot-time flow only).
# It installs NOTHING itself: it only waits for the vendor Upstart job "smallupdate"
# (/etc/init/smallupdate.conf) to consume /smallupd@te and then dumps what the vendor chain logged.
BB=/lab/busybox
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/usr/syno/sbin:/usr/syno/bin:/lab/bin
n=0
while [ "$n" -lt 60 ]; do
    $BB sleep 5
    n=$((n+1))
    if [ -f /tmp/nano_update_notify ] || [ ! -d /smallupd@te ]; then break; fi
done
$BB sleep 8
echo "=== [1] vendor Upstart job 'smallupdate' at boot: waited $n x5s; /tmp/nano_update_notify=$($BB test -f /tmp/nano_update_notify && echo yes || echo no); /smallupd@te exists=$($BB test -d /smallupd@te && echo yes || echo no) ==="
echo '=== [1a] /var/log/upstart/smallupdate.log (job console output) ==='
$BB cat /var/log/upstart/smallupdate.log 2>&1
echo '=== [1b] /var/log/dpkg_upgrade.log (dpkg stdout/stderr redirected by smallupd@ter) ==='
$BB cat /var/log/dpkg_upgrade.log 2>&1
echo '=== [1c] /var/log/dpkg.log ==='
$BB cat /var/log/dpkg.log 2>&1
echo "=== [1d] POC marker files in /tmp: $($BB ls /tmp | $BB grep -c POC_MARKER) ==="
$BB ls -la /tmp | $BB grep POC_MARKER
for f in /tmp/POC_MARKER_*; do echo "--- $f"; $BB cat "$f"; done
echo '=== [1e] dpkg -l ==='
/usr/bin/dpkg -l 2>&1 | $BB grep -E 'Name|selfcheck|evil|poc-'
echo '=== [1f] /usr/syno/selfcheck/listorder ==='
$BB cat /usr/syno/selfcheck/listorder 2>&1
echo '=== [1g] files shipped by the attacker-built packages ==='
$BB ls -la /usr/syno/etc/poc_evil_payload.txt /usr/syno/etc/poc_mismatch_payload.txt 2>&1
echo '<<<POCDONE>>>'
$BB sleep 2
$BB poweroff -f
