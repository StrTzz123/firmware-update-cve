#!/usr/bin/env bash
set -eu
python out/make_ram.py "$1" >"out/ram-$1.log" 2>&1 || { cat "out/ram-$1.log"; exit 1; }
if [ "$1" != stock ]; then
   { diff -au _work/latest/rootfs/usr/bin/sh_lib.sh _work/sh_lib.ports.sh || test $? -eq 1
     diff -au _work/latest/rootfs/etc/inittab _work/inittab.ports || test $? -eq 1
     if [ "$1" = final ]; then diff -au _work/latest/rootfs/usr/bin/driverinit.sh _work/driverinit.final.sh || test $? -eq 1; fi
   } >"out/guest-$1.diff"
fi
