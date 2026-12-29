#!/usr/bin/env bash
# Requires a fresh _work, populated only with temporary/cache directories.
set -eu
7z x -y -o_work/outer sample.fw >out/outer.log
7z x -y -o_work/latest _work/outer/*/Latest*/*.zip >out/unpack.log
7z x -y -o_work/transition _work/outer/*/Transition*/*.zip >>out/unpack.log
for n in latest transition; do
   binwalk "_work/$n/Program.bin" >"out/binwalk-$n.txt" 2>&1
done
# Direct unsquashfs -offset 3115766 on Program.bin showed interleaved OOB data.
# Use YAFFS tags to restore the entire rootfs.fs before extracting it.
python out/unpack.py >out/components.txt
for n in latest transition; do
    rc=0
    unsquashfs -processors 4 -no-progress -d "_work/$n/rootfs" "_work/$n/program/rootfs.fs" >"out/unsquash-$n.log" 2>&1 || rc=$?
    echo "$rc" >"out/unsquash-$n.exit"
    if [ "$rc" = 2 ]; then
        grep -q 'because you.*not superuser' "out/unsquash-$n.log"
    elif [ "$rc" != 0 ]; then
        cat "out/unsquash-$n.log"; exit "$rc"
    fi
    test -s "_work/$n/rootfs/bin/busybox"
done
bash out/layout.sh
bash out/platform.sh
