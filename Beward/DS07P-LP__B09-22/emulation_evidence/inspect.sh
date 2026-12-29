set -eu
file -L sample.fw _work/udx/*
cat _work/udx/readme.txt; echo
"$PY" out/unpack.py
cd _work/rootfs
echo '=== Executables, modules, shared libraries, kernel, archives ==='
file usr/ix3000 usr/kernel.img usr/openssl usr/sbin/* sbin/* lib/* komod/* usr/*.tar web/*.tar
echo '=== Main program ==='
readelf -h -A -l -d usr/ix3000
echo '=== Kernel & platform ==='
strings -a usr/kernel.img | grep -Ei 'hi35|hisilicon|linux-4.9' | head -40
echo '=== Guest base check ==='
for p in init sbin/init etc/inittab etc/init.d/rcS bin/sh bin/busybox lib/ld*.so* lib/libc.so*; do if test -e "$p"; then ls -l "$p"; else echo "missing /$p"; fi; done
