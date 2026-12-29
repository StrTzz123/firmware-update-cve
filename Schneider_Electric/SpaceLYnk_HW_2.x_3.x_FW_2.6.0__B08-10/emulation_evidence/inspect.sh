#!/bin/bash
set -eu
source "$HOME/lab_runs/B08-10/out/env.sh"
(
  cd "$W/rootfs"
  for f in usr/bin/luajit usr/bin/eibd lib/libc.so sbin/sysupgrade; do
    file "$f"
    if file -b "$f" | grep -q ELF; then readelf -h "$f"; fi
  done
  printf 'tar member count (including .) = '
  tar -tf "$W/payload" | wc -l
  sha256sum "$W"/zip/*.img "$W/payload.gz" "$W/payload" www/index.html
) >> "$OUT/layout.txt"
(
  cd "$W/rootfs"
  for f in etc/inittab etc/preinit etc/init.d/rcS etc/config/network etc/init.d/nginx; do
    printf '\n=== /%s ===\n' "$f"
    cat "$f"
  done
  ls -l etc/rc.d/S*
  grep -E ' (listen|root|index|ssl_certificate|include) ' etc/nginx.conf
  cd "$HOME/IotAgentQemu"
  "$HOME/.conda/envs/iotverify/bin/python" - "$W/rootfs" <<'PY'
import sys
from pathlib import Path
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile
from experiments.mvp_guardrailed_harness.run_dcal37_emulation_benchmark import discover_companion_init_daemons
root=Path(sys.argv[1])
p=discover_firmware_profile(root,firmware_id=root.name)
print('=== harness profile (no VM) ===')
for key,val in vars(p).items():
    if 'web' in key or 'daemon' in key or 'launch' in key or key in ('arch','bus_mode'): print(key,repr(val))
print('companion init daemons',discover_companion_init_daemons(p,root))
PY
) >"$OUT/init-info.txt" 2>&1
