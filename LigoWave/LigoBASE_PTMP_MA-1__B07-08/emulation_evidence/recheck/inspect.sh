#!/bin/bash
set -euo pipefail
source "$HOME/lab_runs/B07-08/out/recheck/env.sh"
{
  date -Is
  uname -srmo
  qemu-system-arm --version
  qemu-system-arm -machine help | grep -Ei 'armada|marvell|^virt '
  "$PY" -c 'import sys,importlib.metadata; print(sys.version); print("ubi-reader",importlib.metadata.version("ubi-reader"))'
  curl -V
  ls -1 "$K/modules"
  grep -E 'CONFIG_(BINFMT_MISC|MTD_UBI|UBIFS_FS|BRIDGE|VIRTIO_NET|VIRTIO_MMIO)=' "$K/config-6.1.0-50-armmp"
  file "$K/vmlinuz-6.1.0-50-armmp" "$R/boot/uImage"
  sha256sum "$R/boot/uImage" "$K/vmlinuz-6.1.0-50-armmp" "$K"/modules/{failover,net_failover,virtio_mmio,virtio_net}.ko emu_boot_probe.py
  echo '--- Startup entry points (inside extracted rootfs) ---'
  cd "$R"
  cat version
  ls -l linuxrc sbin/init sbin/system_boot sbin/system_start usr/sbin/{httpd,launchd,wsxavante,fwupdate}
  grep -nE 'mtd4|ubi1|binfmt_misc|/sbin/init' linuxrc
  cat etc/inittab
  grep -nE 'binfmt_misc|eeprom -j|system_start|system_boot|factoryd' etc/rc.d/rc.sysinit
  grep -nE 'FALLBACK_IP_DEFAULT|scenario.lua|default.json|mini_config' sbin/system_start_fallbacking.sh
  tar tvf usr/www/skin.tar | grep -E ' (index.html|ptmp-master.js|styles/(bootstrap.min|ui_style).css)$'
} >"$O/environment.txt" 2>&1
dd if="$R/boot/uImage" of="$W/firmware.zImage" bs=64 skip=1 status=none
file "$W/firmware.zImage" >>"$O/environment.txt"
isolate_lab binwalk "$R/boot/uImage" >"$O/kernel-binwalk.txt"
