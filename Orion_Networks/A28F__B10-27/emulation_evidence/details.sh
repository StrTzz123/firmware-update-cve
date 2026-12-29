#!/bin/bash
set -eu
. "$HOME/lab_runs/B10-27/out/env.sh"
{
  echo '=== All archive and unpacked image files ==='
  ls -lR _work/package _work/images
  readelf -lSW _work/images/NOS.bin
  echo '=== Magic in Bootstrap.bin (not at file start) ==='
  od -Ax -tx1z -j $((0xdb780)) -N 64 _work/images/Bootstrap.bin
  echo '=== QEMU platform ==='
  qemu-system-mips --version
  qemu-system-mips -machine help
  qemu-system-mips -cpu help
} >> "$OUT/layout.txt" 2>&1

readelf -p .wrs_build_vars _work/images/NOS.bin >> "$OUT/layout.txt"
