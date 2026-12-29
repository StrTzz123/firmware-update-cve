#!/usr/bin/env bash
# Record only firmware structure, supported boot/board information and module metadata.
set -euo pipefail
source out/qt242/env.sh
E=out/qt242
{
  date -Is; hostname; uname -a; stat sample.fw
  sha256sum sample.fw emu_boot_probe.py; file sample.fw
  command -v file readelf 7z qemu-system-arm ss curl python
  qemu-system-arm --version; python -V
} >"$E/inputs.txt"
HOME="$LAB/_work/qt242/home" 7z l sample.fw >"$E/zip-list.txt"
bash "$E/unpack.sh"
bash "$E/probe.sh"
