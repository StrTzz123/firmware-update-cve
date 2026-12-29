#!/usr/bin/env bash
set -eu
pkg=(_work/dist/*/update.pkg)
root=_work/rootfs
ipc=$root/mnt/mtd/ipc
unzip -n "$ipc/config_default.zip" -d "$root" >out/unzip-default.log
{
  sha256sum sample.fw "${pkg[0]}" emu_boot_probe.py
  file sample.fw "${pkg[0]}"
  unzip -l sample.fw
  unzip -l "${pkg[0]}"
  for f in "$ipc"/{ipc_server,onvif,config_default.zip}; do unzip -l "$f"; done
  echo 'Expanded tree, including default config and executable ZIPs'
  find "$root" -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
  cat "$ipc/firmware.ini.new" "$ipc/web/web.ini"
  for f in "$ipc"/{tmpfs/ipc_server,tmpfs/onvif,mdns,update/update_client,libiniparser.so,libNetLib.so}; do
    file "$f"
    readelf -h "$f"
    readelf -A "$f"
    readelf -l "$f" | grep -F 'interpreter' || true
    readelf -d "$f" | grep NEEDED || true
  done
  echo 'Base image paths in update'
  for f in /sbin/init /bin/sh /lib/ld-linux.so.3 /lib/libc.so.6 /lib/libssl.so.1.0.0 /lib/libcrypto.so.1.0.0 /lib/libiconv_plug.so /mnt/mtd/ipc/libiconv_plug.so /mnt/mtd/ipc/conf/config_priv.ini /mnt/mtd/ipc/conf/config_devtype.ini /mnt/mtd/ipc/conf/config_platform.ini /mnt/mtd/ipc/conf/wifi.conf; do
    if test -e "$root$f"; then echo "present $f"; else echo "missing $f"; fi
  done
  grep -E '^(httpport|ipaddr|dhcp|rtspport|rtpport|rtmpport)' "$ipc/conf/config_net.ini"
  grep -E '^(ovenable|ovmgmtport)' "$ipc/conf/config_onvif.ini"
  echo 'Packaged board modules'
  find "$ipc/modules" -type f | wc -l
  echo 'Total expanded regular files'
  find "$root" -type f | wc -l
} >out/layout.txt 2>&1
