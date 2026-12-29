#!/bin/bash
set -euo pipefail
/usr/bin/clang --target=mips64-linux-gnuabin32 -mabi=n32 -march=mips64r2 -msoft-float -fPIC -ffreestanding -O2 -c out/umi.c -o _work/umi.o
/usr/bin/ld.lld -m elf32btsmipn32 -shared --hash-style=sysv -o _work/umi.so _work/umi.o
bash out/diagnose.sh
sed -i '/^export LD_LIBRARY_PATH=\/pfrm2.0\/lib$/a export LD_PRELOAD=/lab/umi.so' _work/rc
sed -i 's|^mknod /dev/octcrypto .*|echo "[lab] Malta has no /dev/octcrypto"|' _work/sslvpnInit
python out/pack.py lab/start=out/start.sh lab/observe=out/observe-diag.sh sbin/rc=_work/rc pfrm2.0/etc/sqliteInit=_work/sqliteInit pfrm2.0/etc/sslvpnInit=_work/sslvpnInit lab/umi.so=_work/umi.so "$@"
