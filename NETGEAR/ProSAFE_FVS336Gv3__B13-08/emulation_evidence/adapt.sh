#!/bin/bash
set -euo pipefail
for name in umi software; do
  /usr/bin/clang --target=mips64-linux-gnuabin32 -mabi=n32 -march=mips64r2 -msoft-float -fPIC -ffreestanding -O2 -c out/"$name".c -o _work/"$name".o
  /usr/bin/ld.lld -m elf32btsmipn32 -shared --hash-style=sysv -o _work/"$name".so _work/"$name".o
  file _work/"$name".so
done
bash out/diagnose.sh
sed -i '/^export LD_LIBRARY_PATH=\/pfrm2.0\/lib$/a export LD_PRELOAD=/lab/umi.so' _work/rc
sed -i 's|^\$PFRM_SSLVPN_DIR/bin/httpd$|LD_PRELOAD=/lab/umi.so:/lab/software.so $PFRM_SSLVPN_DIR/bin/httpd|;s|^/var/sslvpn/var/httpdKeepAlive.sh \&$|LD_PRELOAD=/lab/umi.so:/lab/software.so /var/sslvpn/var/httpdKeepAlive.sh \&|' _work/sslvpnInit
python out/pack.py lab/start=out/start.sh lab/observe=out/observe-diag.sh sbin/rc=_work/rc pfrm2.0/etc/sqliteInit=_work/sqliteInit pfrm2.0/etc/sslvpnInit=_work/sslvpnInit lab/umi.so=_work/umi.so lab/software.so=_work/software.so "$@"
