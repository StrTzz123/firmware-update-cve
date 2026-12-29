#!/usr/bin/env bash
set -eu
# Invoked from the run directory with TMPDIR, XDG_CACHE_HOME and PATH set.
mkdir -p _work/pkg
tar --no-same-owner --no-same-permissions -xf sample.fw -C _work/pkg
(cd _work/pkg && md5sum -c md5sum) > out/manifest-check.txt
# Preserve original mode bits inside private _work. Never run the guest binaries on the host.
(umask 000; unsquashfs -no-progress -processors 3 -d _work/rootfs _work/pkg/rootfs.sfs) >out/unsquashfs.log 2>&1
{
 file -L sample.fw
 tar tvf sample.fw
 file _work/pkg/*
 cat _work/pkg/VERSIONS _work/pkg/uEnv.txt
 unsquashfs -s _work/pkg/rootfs.sfs
 cd _work/rootfs
 ls -l sbin/init
 for b in bin/busybox usr/sbin/httpd usr/sbin/configdb usr/sbin/afud; do
    file "$b"
    readelf -h "$b"
    readelf -l "$b" | grep 'interpreter' || :
 done
 printf '\n=== SquashFS directory listing (original permissions, symlinks and sizes) ===\n'
 unsquashfs -lln ../pkg/rootfs.sfs
} >out/layout.txt 2>&1
