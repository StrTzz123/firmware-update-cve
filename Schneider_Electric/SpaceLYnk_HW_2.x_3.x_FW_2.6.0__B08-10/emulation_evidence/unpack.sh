#!/bin/bash
set -e
source "$HOME/lab_runs/B08-10/out/env.sh"
{
file sample.fw
7z l sample.fw
7z x -o"$W/zip" sample.fw
img=$(echo "$W"/zip/*.img)
file "$img"
od -Ax -tx1z -N256 "$img"
HOME="$W" binwalk "$img"
} >"$OUT/layout.txt" 2>&1
{
# SLX6 ASCII header, the gzip member begins at byte 1637825, zero based.
tail -c +1637826 "$img" >"$W/payload.gz"
gzip -dc "$W/payload.gz" >"$W/payload"
file "$W/payload"
od -Ax -tx1z -N128 "$W/payload"
} >>"$OUT/layout.txt" 2>&1
{
tar -tvf "$W/payload"
mkdir "$W/rootfs"
tar --no-same-owner -xpf "$W/payload" -C "$W/rootfs"
cd "$W/rootfs"
ls -ld sbin/init bin/sh
for f in bin/busybox usr/sbin/nginx usr/sbin/redis-server usr/sbin/bacnet usr/sbin/mosquitto sbin/fwsplit; do
  file "$f"
  readelf -h "$f" || true
done
} >>"$OUT/layout.txt" 2>&1
