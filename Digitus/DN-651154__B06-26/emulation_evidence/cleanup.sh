#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B06-26" || exit 1
[ "$w" = "$PWD/_work" ] && [ ! -L "$w" ] || exit 1
# Keep other users' commands out of the evidence. Never signal a shared VM.
{
  date -Is
  echo '$ pgrep -a qemu-system  (other workloads omitted)'
  processes=$(pgrep -a qemu-system || test $? -eq 1)
  own=$(printf '%s\n' "$processes" | grep -E ' -name B06-26-|/lab_runs/B06-26/' || :)
  if [ -n "$own" ]; then printf '%s\n' "$own"; echo 'VM still active, aborting cleanup'; exit 1; fi
  echo 'B06-26 QEMU processes: 0'
  sha256sum -c out/sample.sha256
  rm -rf -- "$w"
  test ! -e "$w"
  echo '_work removed'
} > "$out/cleanup.txt"
cat "$out/cleanup.txt"
