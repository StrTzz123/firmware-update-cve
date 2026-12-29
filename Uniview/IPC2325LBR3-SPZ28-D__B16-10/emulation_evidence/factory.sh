#!/bin/sh
echo '[lab] diagnostic, vendor property setup and default config'
if pidof mwareserver || pidof property_service; then exit 0; fi
cd /
sed -n '207,335p' /program/bin/init.sh >/tmp/lab-properties
sed -n '2,91p' /program/bin/mware_init.sh >/tmp/lab-prep
. /tmp/lab-properties
. /tmp/lab-prep
echo "[lab] cfgtool rc=$?"
if [ -s /config/default_cfg.xml ] && [ ! -s /config/config_a.xml ]; then
    echo '[lab] RAM only, copying cfgtool default_cfg.xml to config_a.xml'
    cp /config/default_cfg.xml /config/config_a.xml
fi
ls -l /config/*xml
cp /program/www/ssl_cert.pem /config/
cp /program/www/ssl_cert_nobrand.pem /config/
ifconfig lo up
cd /program/lib/
ulimit -c 0
echo '[lab] starting mwareserver directly'
/program/bin/mwareserver &
app=$!
echo "[lab] mwareserver pid=$app"
(
    sleep 4
    echo '[lab] middleware log snapshot'
    for f in /tmp/stateofmware /tmp/MW_MWARE00.log /tmp/MW_DRV00.log /tmp/ISP_*00.log; do
        if [ -f "$f" ]; then
            echo "[lab] LOG $f"
            cat "$f"
            echo
            echo "[lab] ENDLOG $f"
        fi
    done
    ps
    netstat -lntup
) &
wait "$app"
echo "[lab] mwareserver wait rc=$?"

