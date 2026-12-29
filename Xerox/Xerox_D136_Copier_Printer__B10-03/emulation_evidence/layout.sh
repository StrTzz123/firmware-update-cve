#!/usr/bin/env bash
set -eu
cat out/sample.sha256 out/archive.txt
file sample.fw _work/zip/*
cat _work/manifest
echo "Extracted firmware files, bytes"
find _work/zip _work/rom _work/romfs -type f -printf '%p\t%s\n' | LC_ALL=C sort
echo 'Main ROMs, raw kernels and native embedded ELF files (no generated launch wrappers)'
file _work/rom/*.raw _work/rom/rom-*.bin _work/romfs/* _work/rom/*.o
for f in _work/rom/*.raw _work/rom/rom-*.bin _work/romfs/* _work/rom/*.o; do
    echo "--- readelf -h $f ---"
    readelf -h "$f" 2>&1 || echo "readelf exit $?"
done
echo 'Selected main-image OS strings and offsets'
strings -tx _work/rom/vx-main.raw | grep -E '(WIND version 2.9|PPC440|VxWorks 6.3)$'
