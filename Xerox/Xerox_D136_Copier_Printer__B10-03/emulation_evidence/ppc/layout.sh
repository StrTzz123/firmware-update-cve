#!/usr/bin/env bash
set -eu
cat out/sample.sha256 out/archive.txt
file -L sample.fw _work/ppc/zip/*
cat _work/ppc/manifest
echo "Extracted firmware files, bytes"
find _work/ppc/zip _work/ppc/rom _work/ppc/romfs -type f -printf '%p\t%s\n' | LC_ALL=C sort
echo 'Main ROMs, raw kernels and native embedded ELF files (no generated launch wrappers)'
file _work/ppc/rom/*.raw _work/ppc/rom/rom-*.bin _work/ppc/romfs/* _work/ppc/rom/*.o
for f in _work/ppc/rom/*.raw _work/ppc/rom/rom-*.bin _work/ppc/romfs/* _work/ppc/rom/*.o; do
    echo "--- readelf -h $f ---"
    readelf -h "$f" 2>&1 || echo "readelf exit $?"
done
echo 'Selected main-image OS strings and offsets'
strings -tx _work/ppc/rom/vx-main.raw | grep -E '(WIND version 2.9|PPC440|VxWorks 6.3)$'
