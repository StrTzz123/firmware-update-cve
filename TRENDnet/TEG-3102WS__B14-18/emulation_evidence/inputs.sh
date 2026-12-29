#!/bin/bash
set -euo pipefail
cd "$BASE"
{
  echo '== Host, timestamp, tools =='
  date -Is; hostname
  for t in 7z tar xz python cpio binwalk readelf qemu-system-mips curl ss; do command -v "$t"; done
  sha256sum emu_boot_probe.py "$HOME"/IotAgentQemu/experiments/mvp_guardrailed_harness/resource_closure.py
  echo '== BIX header =='
  od -Ax -tx1z -N 64 "$W/inner/image/series_vmlinux.bix"
  cat "$W/inner/image/supportlist.txt"; echo
  echo '== Original firmware init selection =='
  cd "$W/rootfs"
  cat etc/inittab etc/version
  grep -nE '(^[[:space:]]*(ubusd &|uhttpd -p|/bin/uhttpd_process_change.sh|Mercury.snos|insmod drivers/net/switch|dropbear_port=|dropbear -p)|magicnum=|ubiattach /dev/ubi_ctrl)' etc/rc
  grep -nE 'uhttpd -p 80 ' bin/uhttpd_process_change.sh
  ls -l bin/{uhttpd,ubusd,Mercury.snos} www/index.html
  echo '== Detection candidate paths in resource_closure.py =='
  grep -n 'uhttpd' "$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness/resource_closure.py"
  echo '== Modules =='
  for f in lib/modules/3.18.24/kernel/drivers/net/switch/rtcore/rtcore.ko "$HOME/datasets/kernels/mipseb/modules/pcnet32.ko"; do
    file "$f"; readelf -p .modinfo "$f" | grep -E 'vermagic|depends='
  done
  echo '== Web files =='
  sha256sum www/index.html www/asset-manifest.json www/manifest.json www/faviconTrendnet.ico www/static/js/*.js www/static/css/*.css
} >"$O/boot-inputs.txt"

