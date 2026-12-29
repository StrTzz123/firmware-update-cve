#!/bin/sh
# Diagnostic only. The normal init.sh reached its no-device-name exit first.
echo '[lab] read prototype via original tool'
/program/bin/manuinfotool get PROTOTYPE_NAME
echo "[lab] manuinfotool exit=$?"
wc -c /tmp/manuinfo
if pidof mwareserver || pidof property_service; then
    echo '[lab] services already launched'
    exit 0
fi
echo '[lab] starting vendor property service and middleware script separately'
export LD_LIBRARY_PATH=/program/lib
mkdir -p /dev/socket
touch /dev/.coldboot_done
/program/bin/property_service &
sleep 1
/bin/sh -x /program/bin/mware_init.sh
echo "[lab] mware_init.sh exit=$?"
sleep 2
ls -l /config /dev/socket /tmp/*log
for f in /tmp/mstar00.log /tmp/stateofmware; do
    if [ -f "$f" ]; then echo "[lab] $f"; tail -n 25 "$f"; fi
done
