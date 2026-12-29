#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$HOME/lab_runs/B16-11"
B="$PWD"
O="$B/out"
if [[ ${B16_REPLAY:-} =~ ^replay\.[[:alnum:]]+$ ]]; then O="$B/out/$B16_REPLAY"; fi
{
  date -u
  echo 'pgrep -a qemu-system (retain only commands referencing this run directory)'
  all=$(pgrep -a qemu-system || [ "$?" -eq 1 ])
  if printf '%s\n' "$all" | grep -F "$B/"; then echo "B16-11 VM still active"; exit 1; fi
  echo "No B16-11 QEMU process. Unrelated instances left untouched."
  sha256sum sample.fw emu_boot_probe.py > "$O/checksums.after"
  if [ -e "$O/checksums.before" ]; then sha256sum -c "$O/checksums.before"; fi
  [ ! -L "$B/_work" ]
  rm -rf -- "$B/_work"
  [ ! -e "$B/_work" ]
  echo 'Removed _work/'
} > "$O/cleanup.log" 2>&1
cat "$O/cleanup.log"
