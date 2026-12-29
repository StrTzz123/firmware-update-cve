#!/lab/busybox sh
# B02-15 PoC observer.
# Phase 1 only WAITS for the vendor Upstart job "smallupdate" (/etc/init/smallupdate.conf) to consume
# /smallupd@te at boot and then dumps what the vendor chain (smallupd@ter -> /usr/bin/dpkg) logged.
# Phase 2/3 are direct, read-only/labelled tests of the vendor dpkg / debsig-verify on spare copies.
BB=/lab/busybox
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/usr/syno/sbin:/usr/syno/bin:/lab/bin
DEBS="selfcheck-cu3_5.2-9366-s3_all.deb selfcheck-cu1_5.2-9366-s1_all.deb selfcheck-cu2_5.2-9366-s2_all.deb evil-cypress-bin_5.2-9366-s3_all.deb poc-cypress-bin_5.2-0001-s3_all.deb"
n=0
while [ "$n" -lt 60 ]; do
    $BB sleep 5
    n=$((n+1))
    if [ -f /tmp/nano_update_notify ] || [ ! -d /smallupd@te ]; then break; fi
done
$BB sleep 5
echo "=== [1] vendor Upstart job 'smallupdate' at boot: waited $n x5s; /tmp/nano_update_notify=$($BB test -f /tmp/nano_update_notify && echo yes || echo no); /smallupd@te exists=$($BB test -d /smallupd@te && echo yes || echo no) ==="
echo '=== [1a] /var/log/upstart/smallupdate.log (job console output) ==='
$BB cat /var/log/upstart/smallupdate.log 2>&1
echo '=== [1b] /var/log/dpkg_upgrade.log (dpkg stdout/stderr, redirected by smallupd@ter) ==='
$BB cat /var/log/dpkg_upgrade.log 2>&1
echo '=== [1c] /var/log/dpkg.log ==='
$BB cat /var/log/dpkg.log 2>&1
echo '=== [1d] dpkg -l ==='
/usr/bin/dpkg -l 2>&1 | $BB head -40
echo "=== [1e] POC marker files in /tmp after the vendor boot-time install: $($BB ls /tmp | $BB grep -c POC_MARKER) ==="
$BB ls -la /tmp | $BB grep POC_MARKER
for d in $DEBS; do echo "--- [2] /usr/bin/debsig-verify -v /lab/pocdebs/$d"; /usr/bin/debsig-verify -v /lab/pocdebs/$d 2>&1; echo "debsig-verify exit=$?"; done
for d in $DEBS; do
    echo "--- [3] /usr/bin/dpkg -i /lab/pocdebs/$d"
    /usr/bin/dpkg -i /lab/pocdebs/$d 2>&1
    echo "dpkg -i exit=$?"
done
echo "=== [3-sum] POC marker files in /tmp: $($BB ls /tmp | $BB grep -c POC_MARKER) ==="
for f in /tmp/POC_MARKER_*; do echo "--- $f"; $BB cat "$f"; done
echo '=== [3-sum] dpkg -l ==='
/usr/bin/dpkg -l 2>&1 | $BB grep -E 'Name|selfcheck|evil|poc-'
echo '=== [3-sum] /usr/syno/selfcheck/listorder ==='
$BB cat /usr/syno/selfcheck/listorder 2>&1
echo '<<<POCDONE>>>'
$BB sleep 2
$BB poweroff -f
