#!/usr/bin/env bash
set -eu
d=$1
cp "$O/guest-get.py" "$d/b14-get.py"
cp "$O/guest-eth.py" "$d/b14-eth.py"
sed -i '/^sleep 4$/i /usr/bin/python3 -u /b14-eth.py \&' "$d/b14-observe"
sed -i 's/^ps -w$/ps/;s/^sleep 47$/sleep 65/' "$d/b14-observe"
cat >>"$d/b14-observe" <<'GUEST'
echo '=== serial curl ==='
/usr/bin/python3 -u /b14-get.py
sleep 15
snapshot final
echo '=== target and service state ==='
systemctl --no-pager show -p Id -p ActiveState -p SubState -p Result multi-user.target dcn.service nos.service telemetry.service netconfd.service netconfServer.service
systemctl --no-pager list-jobs
ps
mount | grep /mnt
echo '=== observer completed, powering off ==='
systemctl --no-block poweroff
GUEST
