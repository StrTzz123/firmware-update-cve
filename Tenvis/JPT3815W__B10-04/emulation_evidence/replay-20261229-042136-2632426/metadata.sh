#!/bin/bash
set -eu
source "$HOME/lab_runs/B10-04/out/replay-20261229-042136-2632426/env.sh"
qemu-system-mipsel -machine help > "$O/machines.txt"
{ date -Is; uname -smr; qemu-system-mipsel --version; "$PY" --version; go version; clang --version |head -1; ss -V; curl --version |head -1; sha256sum sample.fw emu_boot_probe.py "$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta" "$HOME/datasets/kernels/malta_419_modules"/{mii,pcnet32}.ko "$ROOT"/{bin/{busybox,goahead,nvram_daemon},etc_ro/{inittab,rcS},sbin/internet.sh}; } > "$O/environment.txt"
{
  echo '--- Network parameters (factory file) ---'
  grep -E '^(WebInit|OperationMode|lan_ipaddr|lan_netmask|lan_gateway|lan_dns|lan_staticip|web_port)=' "$ROOT/etc_ro/Wireless/RT2860AP/RT2860_default_esndt"
  echo '--- User interface files (static paths, not live probes) ---'
  (cd "$ROOT"; ls -l etc_ro/web/{index.asp,upgrade.asp,upload_firmware.asp,cgi-bin/upload.cgi,cgi-bin/upload_settings.cgi})
  echo '--- Guest init and card drivers ---'
  file "$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta" "$HOME/datasets/kernels/malta_419_modules"/{mii,pcnet32}.ko
} > "$O/parameters.txt"
