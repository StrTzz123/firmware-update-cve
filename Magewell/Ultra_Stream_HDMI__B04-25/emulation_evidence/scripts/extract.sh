#!/bin/bash
source out/scripts/env.sh
[[ "$(sha256sum sample.fw | cut -d' ' -f1)" = 65d0c60f946288371cc0ee5bb628838c77ed90296809c18ea0c3f0d2ff54ac93 ]] || { echo "unexpected sample"; exit 1; }
mkdir -p "$B/_work"
mkdir "$W"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$O"
{
  date -Is
  uname -sm
  sha256sum sample.fw
  file sample.fw
  unzip -l sample.fw
  unzip -o sample.fw 'ultra_stream_hdmi_rev_?_1_5_372.mwf' -d "$W"
  for fw in "$W"/*.mwf; do
    sha256sum "$fw"
    file "$fw"
    od -Ax -tx1z -N256 "$fw"
  done
} > "$O/layout.txt" 2>&1
binwalk "$W"/*.mwf > "$O/binwalk.txt" 2>&1
(cd "$B" && python -u "$S/unpack.py") >> "$O/layout.txt" 2>&1
{
  for rev in c d e; do
    echo "=== $rev: rootfs ELF and startup ==="
    (cd "$W/$rev/rootfs"; ls -l init sbin/init bin/busybox bin/sh etc/rc{S,5}.d
      cat etc/mw-release etc/inittab etc/fstab
      for exe in bin/busybox.nosuid usr/bin/sbox usr/bin/sc-control usr/sbin/nginx usr/sbin/dropbearmulti usr/sbin/chronyd; do
        if [[ -f "$exe" && ! -L "$exe" ]]; then
          sha256sum "$exe"; file "$exe"; readelf -h "$exe"; readelf -A "$exe"; readelf -d "$exe" | grep NEEDED || :
        fi
      done
    )
  done
} >> "$O/layout.txt" 2>&1
K="$HOME/datasets/kernels/arm_virt"
{
  qemu-system-arm --version
  file "$W/e/kernel@1" "$K/vmlinuz-6.1.0-50-armmp"
  sha256sum "$K/vmlinuz-6.1.0-50-armmp" "$K"/modules/{virtio_mmio,virtio_net,failover,net_failover}.ko
  grep -E '^(CONFIG_(ARM_PSCI|AEABI|RD_XZ|DEVTMPFS|VIRTIO|VIRTIO_NET|VIRTIO_MMIO|JFFS2_FS|MTD|SERIAL_AMBA_PL011_CONSOLE))=' "$K"/config-6.1.0-50-armmp
  echo '=== Rev E appended DTB / module version ==='
  tail -c 17863 "$W/e/kernel@1" | strings | sed -n '1,14p'
  ls "$W/e/rootfs/lib/modules"
  echo '=== Rev E boot scripts and web service config ==='
  ( cd "$W/e/rootfs"
    for f in etc/init.d/{rcS,get-firmware-mode.sh,hi3516aload.sh,fpgafwload.sh,wtdgload.sh,nginx,sbox.sh} etc/nginx/nginx.conf usr/share/web-data/index.html; do
      echo "--- $f"; cat "$f"; echo
    done
    sha256sum usr/share/web-data/index.html usr/share/web-data/static/css/app.*css usr/share/web-data/static/js/{manifest,app,vendor}.*js
  )
} >> "$O/layout.txt" 2>&1
qemu-system-arm -machine help > "$O/machines.txt"

{
   echo '=== C/D/E comparisons ==='
   sha256sum "$W"/{c,d,e}/rootfs/{usr/bin/sbox,usr/sbin/nginx,etc/nginx/nginx.conf,usr/share/web-data/index.html,bin/busybox.nosuid}
   echo '=== Reference DTB, firmware mode and flash metadata (read only) ==='
   ls -l "$W/e/rootfs"/{sbin/init,bin/busybox,init}
   echo '=== Helper ==='
   sha256sum emu_boot_probe.py
   python -B emu_boot_probe.py --help
} >> "$O/layout.txt" 2>&1
