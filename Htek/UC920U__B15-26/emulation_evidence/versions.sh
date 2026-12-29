#!/usr/bin/env bash
set -eu
{
  date -u '+%FT%TZ'; hostname; uname -srmo
  printf 'workspace=%s\n' "$B"
  for name in 7z binwalk ubireader_extract_files readelf file qemu-system-arm curl ss; do command -v "$name"; done
  "$PY" -V
  "$PY" -c 'from importlib.metadata import version; print("ubi-reader",version("ubi-reader"))'
  qemu-system-arm --version
  curl --version
  sha256sum emu_boot_probe.py "$HOME"/datasets/kernels/arm_virt/{vmlinuz-*,modules/{virtio_mmio,virtio_net,virtio-rng,failover,net_failover,virtio_console}.ko}
  cd "$HOME/IotAgentQemu"; "$PY" "$B/emu_boot_probe.py" --help
} >out/environment.txt 2>&1
