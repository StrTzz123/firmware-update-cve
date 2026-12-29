#!/usr/bin/env bash
set -eu
cd "$R"
{
  printf '\n## More guest binaries and services\n'
  for i in sbin/rg-upgrade sbin/upgrade_mgmt sbin/ham sbin/lsm.elf; do
     file "$i"; readelf -h "$i"; readelf -l "$i" | grep interpreter || :
  done
  printf '\n## Product and kernel\n'
  head -6 etc/version
  grep -E 'CONFIG_(RTK_MIPS|MIPS_MALTA|BLK_DEV_INITRD|CPU_BIG_ENDIAN|SOC_CPU_TYPE|ARCH_PLATFORM|UBIFS_FS|MTD_UBI)[ =]' "$W"/rpm/Config-*
  for i in sbin/rg-console.ko sbin/lsm_ko.ko sbin/product_info_utils.ko sbin/rtcore.ko; do
    file "$i"; strings "$i" | grep '^vermagic=' || :
  done
  cat "$O/kernel_ubi.txt"
  for i in "$W"/boot/*/kernel/*; do cmp "$i" "$W/rpm/$(basename "$i")"; echo "Identical in kernel volume and outer archive: $(basename "$i")"; done
  printf '\n## Init chain and relevant scripts\n'
  for i in etc/inittab etc/fstab etc/rc.d/rcS.d/S21ham etc/rc.d/rc3.d/{S20dm_app,S20redis-server,S70rg-upgrade,S88httpd}; do
    printf '\n--- %s ---\n' "$i"; ls -l "$i"; cat "$i"
  done
  printf '\n## UBIFS metadata preserved in newc (with guest-only lab additions)\n'
  cat "$O/ubifs_manifest.txt"
} >> "$O/layout.txt"
{
  date -Is; hostname; uname -srm; qemu-system-mips --version; qemu-system-mips -M help
  "$PY" --version; "$PY" -c 'import importlib.metadata as m; print("ubi-reader",m.version("ubi-reader"))'
  curl --version | head -1
  file "$HOME"/datasets/kernels/mipseb/{vmlinux-*,modules/*}
  sha256sum "$HOME"/datasets/kernels/mipseb/{vmlinux-*,modules/*} "$B/emu_boot_probe.py"
} > "$O/environment.txt"
