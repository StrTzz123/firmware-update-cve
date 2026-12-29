#!/bin/bash
set -euo pipefail
r=_work/rootfs
sed 's@/bin/sh ./platformInit 2>/dev/null@/bin/sh ./platformInit 2>/dev/console@' "$r/sbin/rc" >_work/rc
sed '/< \$DB_SQL_FILENAME$/a echo "[lab] schema rc=$?"' "$r/pfrm2.0/etc/sqliteInit" >_work/sqliteInit
sed '/^\$PFRM_SSLVPN_DIR\/bin\/httpd$/a echo "[lab] httpd rc=$?"' "$r/pfrm2.0/etc/sslvpnInit" >_work/sslvpnInit
python out/pack.py lab/start=out/start.sh lab/observe=out/observe-diag.sh sbin/rc=_work/rc pfrm2.0/etc/sqliteInit=_work/sqliteInit pfrm2.0/etc/sslvpnInit=_work/sslvpnInit "$@"
